"""M4 position management: bid/ask fill simulator, ladder execution, stop rules, compliance flat, trade record (§12, §15.4).

Fills use M1 BID and ASK bars (the store holds bid_*, ask_*, mid_* OHLC on every timeframe):
    long  entry/partials: buy at ask / sell at bid   -> limit entry fills when ask_low <= limit; exits trigger on bid
    short entry/partials: sell at bid / buy at ask   -> limit entry fills when bid_high >= limit; exits trigger on ask
Slippage: uniform draw from [0, max_slippage x ATR(14, TF_s)], adverse, applied to STOP and MARKET exits.  Limit fills
(entry, take-profit tranches) fill at the limit or better with no slippage (interpretation; ``slip_on_limits`` switches it on).
Intrabar ordering on an M1 bar is pessimistic: the stop is evaluated before any take-profit on the same bar, and stop
moves made on a bar take effect from the next bar.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import targets as TG

EXIT_REASONS = ("tp1", "tp2", "runner", "stop", "compliance_flat", "circuit_breaker", "re_entry_stop", "manual")


@dataclass
class TradeRecord:
    inst: str
    direction: str
    entry_time: str
    entry_price: float
    stop: float                 # initial literal stop
    tp1: float
    tp2: float | None
    runner: float | None
    qty: float
    fill_spread: float
    slippage: float             # quantity-weighted adverse slippage over all market/stop exits, price units
    realised_r: float = 0.0
    pnl_gbp: float = 0.0
    exit_time: str = ""
    exit_reason: str = ""
    score: int = 0
    tier: str = ""
    env: str = ""
    array: str = ""
    is_reentry: bool = False
    is_pm_sb: bool = False
    tranches: list = field(default_factory=list)
    config_hash: str = ""

    def to_dict(self) -> dict:
        return dict(self.__dict__)


class Position:
    """One trade from fill to flat.  ``on_m1`` consumes M1 bid/ask rows and returns events; ``closed`` flips when flat."""

    def __init__(self, order, fill_time: pd.Timestamp, fill_price: float, fill_spread: float, atr_s: float, cfg,
                 rng: np.random.Generator, gbp_per_quote: float, *, is_reentry: bool = False, is_pm_sb: bool = False,
                 slip_on_limits: bool = False, config_hash: str = ""):
        self.o = order
        self.long = order.direction == "long"
        self.sign = 1 if self.long else -1
        self.fill = fill_price
        self.stop = order.stop_lit
        self.stop0 = order.stop_lit
        self.max_slip = cfg.max_slippage * atr_s if np.isfinite(atr_s) else 0.0
        self.rng = rng
        self.gpq = gbp_per_quote
        self.slip_on_limits = slip_on_limits
        h = abs(order.entry_lit - order.entry)                       # half-spread used at placement
        lad = order.ladder
        off = -h if self.long else h                                  # exits: bid for longs, ask for shorts
        self.tranches: list[dict] = []
        q = order.qty
        if lad.pct1 > 0:
            self.tranches.append(dict(name="tp1", qty=q * lad.pct1, px=lad.tp1 + off))
        if lad.pct2 > 0:
            self.tranches.append(dict(name="tp2", qty=q * lad.pct2, px=lad.tp2 + off))
        if lad.runner is not None and lad.pct_r > 0:
            self.tranches.append(dict(name="runner", qty=q * lad.pct_r, px=lad.runner + off))
        self.tp1_lit = self.tranches[0]["px"]
        self.remaining = q
        self.tp1_done = self.tp2_done = False
        self.closed = False
        self.fills: list[tuple[str, float, float]] = []               # (name, qty, price)
        self.slip_paid = 0.0
        self.rec = TradeRecord(
            inst=order.inst, direction=order.direction, entry_time=str(fill_time), entry_price=fill_price, stop=self.stop0,
            tp1=lad.tp1, tp2=lad.tp2 if lad.pct2 > 0 else None, runner=lad.runner if lad.pct_r > 0 else None, qty=q,
            fill_spread=fill_spread, slippage=0.0, score=order.score, tier=order.tier, env=order.env, array=order.array_rank,
            is_reentry=is_reentry, is_pm_sb=is_pm_sb, config_hash=config_hash)

    # ---- price helpers -------------------------------------------------------------------
    def _slip(self) -> float:
        return float(self.rng.uniform(0.0, self.max_slip))

    def _exit_px(self, base: float, adverse: bool) -> tuple[float, float]:
        s = self._slip() if adverse else 0.0
        return (base - s if self.long else base + s), s

    # ---- one M1 bar ------------------------------------------------------------------------
    def on_m1(self, t: pd.Timestamp, row, *, liquidate: bool = False, halt: bool = False, same_bar_as_fill: bool = False) -> list[dict]:
        ev: list[dict] = []
        if self.closed:
            return ev
        ex = "bid" if self.long else "ask"                    # the side exits trade on
        o, hi, lo = row[f"{ex}_open"], row[f"{ex}_high"], row[f"{ex}_low"]
        if liquidate or halt:
            reason = "compliance_flat" if liquidate else "circuit_breaker"
            px, s = self._exit_px(o, True)
            self._take(self.remaining, px, reason, t, s)
            if liquidate:
                ev.append(dict(type="compliance_flat", inst=self.o.inst, bar_time=str(t), price=px))
            else:
                ev.append(dict(type="circuit_breaker_exit", inst=self.o.inst, bar_time=str(t), price=px))
            return self._finish(t, reason, ev)
        # stop first (pessimistic)
        hit = (lo <= self.stop) if self.long else (hi >= self.stop)
        if hit:
            base = min(self.stop, o) if self.long else max(self.stop, o)
            px, s = self._exit_px(base, True)
            reason = "stop"
            self._take(self.remaining, px, reason, t, s)
            return self._finish(t, "re_entry_stop" if (self.rec.is_reentry and self.realised_r_now() < 0) else reason, ev)
        if same_bar_as_fill:
            return ev
        new_stop = None
        while self.tranches:
            tr = self.tranches[0]
            touched = (hi >= tr["px"]) if self.long else (lo <= tr["px"])
            if not touched:
                break
            base = max(tr["px"], o) if self.long else min(tr["px"], o)             # gap through the limit fills better
            px, s = self._exit_px(base, self.slip_on_limits)
            q = min(tr["qty"], self.remaining)
            self._take(q, px, tr["name"], t, s)
            self.tranches.pop(0)
            if tr["name"] == "tp1":
                self.tp1_done = True
                new_stop = TG.managed_stop(self.o.direction, self.fill, self.tp1_lit, self.stop, True, False)
            elif tr["name"] == "tp2":
                self.tp2_done = True
                new_stop = TG.managed_stop(self.o.direction, self.fill, self.tp1_lit, self.stop, True, True)
            if self.remaining <= 1e-9:
                return self._finish(t, tr["name"], ev)
        if new_stop is not None and new_stop != self.stop:
            TG.validate_stop_move(self.o.direction, self.stop, new_stop)          # never against the position [G]
            ev.append(dict(type="stop_adjustment", inst=self.o.inst, bar_time=str(t), old=self.stop, new=new_stop,
                           reason="tp1_breakeven" if not self.tp2_done else "tp2_trail_to_tp1"))
            self.stop = new_stop
        return ev

    # ---- bookkeeping -------------------------------------------------------------------------
    def _take(self, qty: float, px: float, name: str, t, slip: float) -> None:
        qty = min(qty, self.remaining)
        self.fills.append((name, qty, px))
        self.remaining -= qty
        self.slip_paid += slip * qty
        self.rec.tranches.append(dict(name=name, qty=qty, price=px, time=str(t)))

    def realised_r_now(self) -> float:
        r_price = abs(self.fill - self.stop0)
        if r_price <= 0:
            return 0.0
        pnl = sum(q * self.sign * (p - self.fill) for _, q, p in self.fills)
        return pnl / (self.o.qty * r_price)

    def _finish(self, t, reason: str, ev: list[dict]) -> list[dict]:
        self.closed = True
        r = self.rec
        r.realised_r = self.realised_r_now()
        r.pnl_gbp = sum(q * self.sign * (p - self.fill) for _, q, p in self.fills) * self.gpq
        r.slippage = self.slip_paid / self.o.qty if self.o.qty else 0.0
        r.exit_time, r.exit_reason = str(t), reason
        ev.append(dict(type="trade_closed", inst=self.o.inst, bar_time=str(t), reason=reason, realised_r=r.realised_r))
        return ev


def simulate_entry_fill(order, row) -> float | None:
    """Limit entry on one M1 bid/ask row.  Long: buy at ask, fills when ask_low <= limit (price improves on a gap down);
    short: sell at bid, fills when bid_high >= limit.  Returns the fill price or None."""
    if order.direction == "long":
        if row["ask_low"] <= order.entry_lit:
            return float(min(order.entry_lit, row["ask_open"]))
    else:
        if row["bid_high"] >= order.entry_lit:
            return float(max(order.entry_lit, row["bid_open"]))
    return None
