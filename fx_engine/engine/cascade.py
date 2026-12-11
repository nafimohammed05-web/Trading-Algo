"""Per-instrument cascade driver (Appendix A.1): stages 0-7, ten hard gates, 02:00 NY freeze, rejection log.

Gate numbering follows the spec's Appendix A comments (the numbering in the owner's brief for stages 5-8 differs):
    G1 kill switch / correlation sign-flip kill / direction permitted   G6 displacement (D1-D3)
    G2 bias directional + dollar agrees (strict)                         G7 premium/discount (no chasing)
    G3 approved window (+ PM SB rule)                                    G8 minimum R:R (spread inside)
    G4 event blackout + calm test                                        G9 portfolio / notional / loss halts
    G5 sweep (S1-S6)                                                     G10 cost gate
Other named rejections: 7.5_decoupled, S6_score, stop_too_wide, notional_exhausted, ...

Scope: this driver goes up to a resting limit order (PENDING) and its lifecycle until FILLED/CANCELLED.  Managing an
open position (ladder fills, stop moves, 16:55 liquidation) is M4; the driver emits 'liquidate_all' as an event.

Frozen at 02:00 NY (computed at the first TF_s bar close at/after the freeze instant, then cached for the session):
bias, dollar bias, B4 and the DOL.  Pools stay dynamic (London session pool and new swings appear later) because they
are targets of sweeps, not part of the bias decision.  Interpretation: noted wherever used.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from ..config.params import EngineConfig
from ..data.snorm import lookup as snorm_lookup
from ..data.timeutil import session_end_date, to_ny
from . import bias as BI
from . import events as EV
from . import lifecycle as LC
from . import primitives as P
from . import scoring as SC
from . import stages as S
from . import targets as TG
from .execution import Position, TradeRecord, simulate_entry_fill
from .session import SessionClock

TF_MIN = {"M1": 1, "M5": 5, "M15": 15, "H1": 60, "H4": 240, "D1": 1440}
STATES = ("DORMANT", "ARMED", "SWEPT", "CONFIRMED", "PENDING", "IN_TRADE", "MANAGING", "HALTED")
PM_SB_SIZE_MULT = 0.5      # §11.2 [E]: 0.5x base_risk_pct
MIN_UNITS = 1.0            # PLACEHOLDER broker minimum


# =============================== data container ===================================================
@dataclass
class DxyData:
    s: pd.DataFrame      # DXY at TF_s
    h1: pd.DataFrame
    h4: pd.DataFrame
    d1: pd.DataFrame
    synthetic_ok: bool = True


@dataclass
class InstrumentData:
    inst: str
    tf_s: str
    bars: pd.DataFrame            # TF_s mid/bid/ask + spread
    barc: pd.DataFrame            # TF_c
    h1: pd.DataFrame
    h4: pd.DataFrame
    d1: pd.DataFrame
    atr_s: pd.Series
    atr15_at: np.ndarray          # ATR(14, M15) known at each TF_s bar start
    atrh1_at: np.ndarray          # ATR(14, H1) known at each TF_s bar start
    m1_spread: pd.Series          # live quote spread per M1 bar (index = M1 start, UTC)
    m1_snorm: pd.Series           # s_norm per M1 bar
    dxy: DxyData | None
    gbp_per_quote: callable       # t -> GBP per 1 unit of quote currency
    event_phase: pd.Series | None = None      # per M1; NORMAL if None
    calm: pd.Series | None = None             # per M1
    blocked_sessions: set = field(default_factory=set)   # §7.4 escalation
    m1: pd.DataFrame | None = None            # M1 bid/ask bars for the fill simulator (None -> legacy TF_s mid fills)


# =============================== supporting ledgers =================================================
@dataclass
class RiskLedger:
    """Realised results in R (§12.8): daily halt 2.0R, weekly halt 5.0R."""
    daily: dict = field(default_factory=dict)
    weekly: dict = field(default_factory=dict)

    @staticmethod
    def week_key(t: pd.Timestamp):
        from ..data.timeutil import anchored_bar_start
        return anchored_bar_start(pd.DatetimeIndex([t]), "W1")[0]

    def record(self, session_date, t: pd.Timestamp, r_multiple: float) -> None:
        self.daily[session_date] = self.daily.get(session_date, 0.0) + r_multiple
        wk = self.week_key(t)
        self.weekly[wk] = self.weekly.get(wk, 0.0) + r_multiple

    def halted(self, session_date, t: pd.Timestamp, cfg: EngineConfig) -> str | None:
        if self.daily.get(session_date, 0.0) <= -cfg.daily_loss_limit:
            return "daily_halt"
        if self.weekly.get(self.week_key(t), 0.0) <= -cfg.weekly_loss_limit:
            return "weekly_halt"
        return None


@dataclass
class Portfolio:
    """Shared across instruments (§13): position count, unleveraged notional budget, correlation cap (G9) and a
    directional-exposure WARNING (not a gate).  ``h1`` maps instrument -> H1 mid-close series for the 60-bar
    correlation; Cascade registers its own."""
    cfg: EngineConfig
    equity: float
    positions: dict = field(default_factory=dict)       # inst -> notional GBP (pending + open)
    directions: dict = field(default_factory=dict)      # inst -> 'long' | 'short'
    h1: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)

    def remaining_notional(self) -> float:
        return self.equity * self.cfg.max_leverage - sum(self.positions.values())

    def correlation(self, a: str, b: str, t: pd.Timestamp, window: int = 60) -> float:
        if a not in self.h1 or b not in self.h1:
            return float("nan")
        ra = np.log(self.h1[a][self.h1[a].index + pd.Timedelta(hours=1) <= t]).diff()
        rb = np.log(self.h1[b][self.h1[b].index + pd.Timedelta(hours=1) <= t]).diff()
        j = pd.concat([ra, rb], axis=1, join="inner").dropna().iloc[-window:]
        return float(j.corr().iloc[0, 1]) if len(j) >= window else float("nan")

    def allows(self, inst: str, notional: float, t: pd.Timestamp | None = None, direction: str | None = None) -> str | None:
        if inst in self.positions:
            return "instrument_already_active"
        if len(self.positions) >= self.cfg.max_positions:
            return "max_positions"
        if notional > self.remaining_notional() + 1e-9:
            return "notional_exhausted"
        if t is not None:
            for other in self.positions:
                rho = self.correlation(inst, other, t)
                if np.isfinite(rho) and abs(rho) > self.cfg.rho_portfolio_cap:
                    return f"correlation_cap_{other}"
        if direction is not None and self.positions:
            lng = sum(n for k, n in self.positions.items() if self.directions.get(k) == "long") + (notional if direction == "long" else 0.0)
            sht = sum(n for k, n in self.positions.items() if self.directions.get(k) == "short") + (notional if direction == "short" else 0.0)
            if (lng > 0 and lng > 2 * sht) or (sht > 0 and sht > 2 * lng):
                self.warnings.append(dict(inst=inst, t=str(t), warning="net_exposure_imbalance", long=lng, short=sht))
        return None


@dataclass
class Order:
    inst: str
    direction: str
    entry: float            # mid structural level
    stop: float
    entry_lit: float
    stop_lit: float
    qty: float
    placed_pos: int
    array_rank: str
    far_edge: float
    dol: float
    score: int
    tier: str
    env: str
    ladder: TG.Ladder
    size_mult: float
    notional_gbp: float
    gates: dict
    is_pm: bool = False
    is_reentry: bool = False


class RejectionLog:
    def __init__(self, config_hash: str, engine_logger=None):
        self.rows: list[dict] = []
        self._hash = config_hash
        self._eng = engine_logger
        self._last: dict = {}

    def add(self, inst: str, gate: str, bar_time, reason: str = "", dedupe_key=None, **kw) -> None:
        if dedupe_key is not None:
            if self._last.get((inst, gate)) == dedupe_key:
                return
            self._last[(inst, gate)] = dedupe_key
        row = dict(gate=gate, inst=inst, bar_time=str(bar_time), config_hash=self._hash, reason=reason, **kw)
        self.rows.append(row)
        if self._eng is not None:
            self._eng.rejection(inst, gate, score=kw.get("score"), reason=reason, bar_time=str(bar_time))


@dataclass
class Sess:
    date: pd.Timestamp
    froze: bool = False
    stage1_ok: bool = False
    killed: bool = False
    bias: BI.BiasResult | None = None
    b4: tuple = (0, "none")
    dxy_bias: str = BI.USD_FLAT_INVALID
    dxy_B: float = 0.0
    dol: TG.DOL | None = None
    managing: bool = False
    a_pools: list = field(default_factory=list)
    london_done: bool = False
    orders_placed: int = 0
    open_trade: bool = False
    stopouts: int = 0
    reentries_used: int = 0
    last_stop_pos: int = -1
    morning_traded: bool = False
    pm_stopout: bool = False
    dol_touched: bool = False
    halt_logged: set = field(default_factory=set)


# =============================== the driver =========================================================
class Cascade:
    def __init__(self, data: InstrumentData, cfg: EngineConfig | None = None, *, equity: float | None = None,
                 ledger: RiskLedger | None = None, portfolio: Portfolio | None = None, engine_logger=None,
                 stage1_hook=None, extra_pools: list | None = None, kill_switch: bool = False, seed: int = 0,
                 proxy_legs: dict | None = None):
        self.d = data
        self.cfg = cfg or EngineConfig()
        self.equity = equity if equity is not None else self.cfg.capital_base_gbp
        self.clock = SessionClock(self.cfg)
        self.hash = self.cfg.config_hash()
        self.rej = RejectionLog(self.hash, engine_logger)
        self.eng = engine_logger
        self.ledger = ledger or RiskLedger()
        self.portfolio = portfolio or Portfolio(self.cfg, self.equity)
        self.stage1_hook = stage1_hook
        self.proxy_legs = proxy_legs or {}          # {leg pair: Cascade} for crosses (GBPJPY = GBPUSD x USDJPY)
        self.extra_pools = list(extra_pools or [])
        self.kill_switch = kill_switch
        self.events: list[dict] = []
        self.transitions: list[dict] = []
        self.setup_log: list[dict] = []      # one record per sweep (V1 replay / audit); no effect on decisions
        self.cost_samples: list[dict] = []   # every G10 evaluation (R, spread, s_norm) for the sensitivity surface
        self._cur: dict | None = None
        self.state = "DORMANT"
        self.sess: Sess | None = None
        self.sweep: S.Sweep | None = None
        self.dsp = None
        self.dsp_local = None
        self.env = "NEUTRAL"
        self.confirmed_pos = -1
        self.order: Order | None = None
        self.lockout_until: pd.Timestamp | None = None
        self.gates_seen: dict = {}
        self.rng = np.random.default_rng(seed)
        self.position: Position | None = None
        self.trades: list[TradeRecord] = []
        self.portfolio.h1[data.inst] = data.h1["mid_close"] if len(data.h1) else pd.Series(dtype=float)
        self.pm_trade_open = False
        self.bar_min = TF_MIN[data.tf_s]
        self.idx = data.bars.index
        self.per_day = 24 * 60 // self.bar_min
        # TF_c swing pools: knowable once the confirming TF_c bar has closed
        tfc = {"M5": "M15", "M15": "H1", "H1": "H4"}[data.tf_s]
        self.tfc_min = TF_MIN[tfc]
        sw = P.swings(data.barc, self.cfg.swing_fractal_k)
        c_close = (data.barc.index + pd.Timedelta(minutes=self.tfc_min)).asi8
        self.sw_close = c_close[sw["confirm_pos"].to_numpy()] if len(sw) else np.array([], dtype="int64")
        order = np.argsort(self.sw_close, kind="stable")
        self.sw = sw.iloc[order].reset_index(drop=True) if len(sw) else sw
        self.sw_close = self.sw_close[order] if len(sw) else self.sw_close
        self.sw_fp = (np.searchsorted(self.idx.asi8, self.sw_close, "left") - 1) if len(sw) else np.array([], dtype="int64")
        self.c_close_i8 = c_close

    # ---------------------------------------------------------------- helpers
    def _ny(self, t) -> str:
        return pd.Timestamp(t).tz_convert("America/New_York").strftime("%Y-%m-%d %H:%M")

    def _bar_close_ny(self, pos: int) -> str:
        return self._ny(self.idx[pos] + pd.Timedelta(minutes=self.bar_min))

    def _log_state(self, new: str, trigger: str, t) -> None:
        if self.state == "HALTED" and new != "HALTED":
            return            # a circuit breaker holds until the session/week rolls (new session resets directly)
        if new != self.state:
            if self._cur is not None and self.state in ("SWEPT", "CONFIRMED") and new not in ("SWEPT", "CONFIRMED"):
                self._cur.update(final_state=new, final_trigger=trigger, final_time=self._ny(t))
                self._cur = None
            self.transitions.append(dict(inst=self.d.inst, bar_time=str(t), from_state=self.state, to_state=new,
                                         trigger=trigger, config_hash=self.hash))
            if self.eng is not None:
                self.eng.state_transition(self.d.inst, self.state, new, trigger)
            self.state = new

    def _reject(self, gate: str, t, reason: str = "", dedupe=True, **kw) -> None:
        key = (self.sess.date if self.sess else None, reason) if dedupe else None
        self.rej.add(self.d.inst, gate, t, reason, dedupe_key=key, **kw)

    def _local(self, i: int, back: int = 600):
        w0 = max(0, i - back)
        return self.d.bars.iloc[w0: i + 1], self.d.atr_s.iloc[w0: i + 1], w0

    def _quote(self, t_last: pd.Timestamp) -> tuple[float, float]:
        sp = self.d.m1_spread.asof(t_last)
        sn = self.d.m1_snorm.asof(t_last)
        return float(sp) if pd.notna(sp) else float("nan"), float(sn) if pd.notna(sn) else float("nan")

    # ---------------------------------------------------------------- pools
    def _swing_pools(self, i: int) -> list[P.Pool]:
        lo = np.searchsorted(self.sw_fp, max(0, i - 2 * self.per_day), "left")
        hi = np.searchsorted(self.sw_fp, i - 1, "right")
        out = []
        for k in range(lo, hi):
            r = self.sw.iloc[k]
            fp = int(self.sw_fp[k])
            if 0 <= fp < i:
                out.append(P.Pool("C", str(r.kind), float(r.price), fp, "swing_c"))
        return out

    def _classify_b(self, i: int, pool: P.Pool) -> P.Pool:
        t_close = self.idx.asi8[i] + self.bar_min * 60 * 10**9
        ac = int(np.searchsorted(self.c_close_i8, t_close, "right")) - 1
        base = max(0, ac - 300)
        sw = self.sw[(self.sw["confirm_pos"] <= ac) & (self.sw["pos"] >= base)].copy()
        if sw.empty or not np.isfinite(self.d.atr15_at[i]):
            return pool
        sw[["pos", "confirm_pos"]] -= base
        bs = P.tier_b_equal_levels(self.d.barc.iloc[base: ac + 1], sw, float(self.d.atr15_at[i]), ac - base,
                                   self.cfg.req_eq_tol)
        if any(b.side == pool.side and any(abs(x - pool.price) < 1e-9 for x in b.members) for b in bs):
            return P.Pool("B", pool.side, pool.price, pool.formed_pos, "equal")
        return pool

    def _a_pools_at(self, i: int) -> list[P.Pool]:
        df = self.d.bars
        w0 = max(0, i - 9 * self.per_day)
        loc = df.iloc[w0: i + 1]
        n = len(loc) - 1
        out = P.prev_session_pools(loc, n) + P.prev_week_pools(loc, n) + P.session_pools(loc, n)
        return [replace(p, formed_pos=p.formed_pos + w0) for p in out]

    def _unconsumed(self, pools: list[P.Pool], i: int) -> list[P.Pool]:
        loc, _, w0 = self._local(i, back=9 * self.per_day)
        a15 = float(self.d.atr15_at[i])
        out = []
        for p in pools:
            lp = replace(p, formed_pos=p.formed_pos - w0)
            if not np.isfinite(a15) or P.pool_consumed_pos(lp, loc, a15) is None:
                out.append(p)
        return out

    def _htf_arrays(self, t_close: pd.Timestamp) -> list[TG.PDArray]:
        out: list[TG.PDArray] = []
        for tf, frame, n in (("H1", self.d.h1, 300), ("H4", self.d.h4, 120), ("D1", self.d.d1, 60)):
            f = frame[frame.index + pd.Timedelta(minutes=TF_MIN[tf]) <= t_close].iloc[-n:]
            if len(f) < 20:
                continue
            a = P.atr(f, self.cfg.atr_period)
            out += TG.arrays_from_gaps(P.inefficiencies(f, a, self.cfg.req_gap_min, self.cfg.inversion_conf), tf)
        return [a for a in out if not a.filled]

    # ---------------------------------------------------------------- stage 1
    def _freeze(self, i: int, t_close: pd.Timestamp) -> None:
        s, inst = self.sess, self.d.inst
        s.froze = True
        if self.stage1_hook is not None:
            h = self.stage1_hook(i, t_close)
            s.bias, s.b4, s.dxy_bias, s.dxy_B, s.dol = h["bias"], h.get("b4", (0, "ok")), h["dxy_bias"], h.get("dxy_B", 0.0), h.get("dol")
            agrees = BI.dollar_agrees(inst, s.bias.bias, s.dxy_bias, self.cfg.dxy_agree_mode) and BI.direction_permitted(inst, s.bias.bias)
        else:
            agrees = self._stage1_real(i, t_close)
        s.stage1_ok = bool(agrees)
        if s.bias is None or s.bias.bias == BI.FLAT:
            self._reject("G2", t_close, "bias_flat", B=None if s.bias is None else s.bias.B)
            self._log_state("DORMANT", "bias_flat", t_close)
        elif not BI.direction_permitted(inst, s.bias.bias):
            self._reject("G1", t_close, "direction_not_permitted", bias=s.bias.bias)
            self._log_state("DORMANT", "direction_not_permitted", t_close)
        elif not agrees:
            self._reject("G2", t_close, "dollar_disagrees", bias=s.bias.bias, dollar=s.dxy_bias)
            self._log_state("DORMANT", "dollar_disagrees", t_close)
        elif s.dol is None:
            self._reject("G2", t_close, "no_dol", bias=s.bias.bias)
            self._log_state("DORMANT", "no_dol", t_close)
        else:
            self._log_state("ARMED", "frozen_bias_ok", t_close)

    def leg_bias(self, t_close: pd.Timestamp) -> str:
        """Frozen bias of this (leg) instrument at ``t_close``, computed with its own bars/DXY; used for cross proxies."""
        i = int(self.d.bars.index.searchsorted(t_close - pd.Timedelta(minutes=self.bar_min), "left"))
        if i <= 0 or i >= len(self.d.bars):
            return BI.FLAT
        saved = self.sess
        self.sess = Sess(date=pd.Timestamp(t_close).normalize())
        try:
            self._stage1_real(i, t_close)
            return self.sess.bias.bias if self.sess.bias is not None else BI.FLAT
        finally:
            self.sess = saved

    def _cross_b4(self, t_close: pd.Timestamp) -> tuple[int, str]:
        """Cross proxy for B4 (owner 2026-12-05, minimum version).  GBPJPY = GBPUSD x USDJPY, so the legs imply a GBPJPY
        direction only when GBPUSD and USDJPY biases point the SAME way in pair terms (both LONG: GBP up vs USD and JPY
        down vs USD -> GBPJPY long; both SHORT -> short).  Equal DOLLAR direction would net out, so it carries no signal.
        Flat or opposed legs -> 0."""
        legs = [self.proxy_legs[k].leg_bias(t_close) for k in ("GBPUSD", "USDJPY") if k in self.proxy_legs]
        if len(legs) != 2:
            return 0, "no_legs"
        if legs[0] == legs[1] == BI.LONG:
            return 1, "ok"
        if legs[0] == legs[1] == BI.SHORT:
            return -1, "ok"
        return 0, "legs_flat_or_mixed"

    def _stage1_real(self, i: int, t_close: pd.Timestamp) -> bool:
        s, d, cfg, inst = self.sess, self.d, self.cfg, self.d.inst
        d1c, h4c = BI.closed_bars(d.d1, "D1", t_close), BI.closed_bars(d.h4, "H4", t_close)
        if len(d1c) < 30 or len(h4c) < 30:
            s.bias = BI.BiasResult(BI.FLAT, 0.0, {})
            return False
        price = float(d.bars["mid_close"].iloc[i])
        atr_h1 = float(d.atrh1_at[i])
        a_pools = self._unconsumed(self._a_pools_at(i), i)
        s.a_pools = a_pools
        arrays = self._htf_arrays(t_close)
        # B4 (location gate needs the DOL for the divergence's implied direction)
        b4 = (0, "no_dxy")
        cross = inst in BI.CROSS_PROXY and bool(self.proxy_legs)
        if cross:
            b4 = self._cross_b4(t_close)
        elif d.dxy is not None:
            loc, _, w0 = self._local(i, back=300)
            dx = d.dxy.s[d.dxy.s.index.isin(loc.index)]
            sig, st = BI.divergence_signal(inst, loc, dx, True, cfg)
            if sig != 0 and st == "ok":
                direction = "long" if sig > 0 else "short"
                pools_all = a_pools + self._swing_pools(i)
                dol_dir = TG.select_dol(price, direction, pools_all, atr_h1)
                tail = loc.iloc[-cfg_lookback:]
                swing_px = float(tail["mid_low"].min()) if sig > 0 else float(tail["mid_high"].max())
                inside = any(a.lo <= swing_px <= a.hi for a in arrays)
                near = dol_dir is not None and BI.near_dol(swing_px, dol_dir.level, atr_h1)
                b4 = (sig, "ok") if (inside or near) else (0, "gate2_location")
            else:
                b4 = (sig, st)
        s.b4 = b4
        s.bias = BI.compute_bias(d1=d1c, h4=h4c, price=price, tier_a_pools=a_pools, atr_h1=atr_h1,
                                 b4_signal=b4[0], cfg=cfg)
        # dollar bias
        if cross:
            s.dxy_bias, s.dxy_B = BI.USD_FLAT, 0.0      # no USD leg: the leg proxy replaces the dollar gate (below)
        elif d.dxy is None:
            s.dxy_bias = BI.USD_FLAT_INVALID
        else:
            dxs = d.dxy.s[d.dxy.s.index + pd.Timedelta(minutes=self.bar_min) <= t_close]
            valid = BI.series_valid(dxs, t_close, self.bar_min, 2, d.dxy.synthetic_ok)
            dd1, dh4 = BI.closed_bars(d.dxy.d1, "D1", t_close), BI.closed_bars(d.dxy.h4, "H4", t_close)
            if valid and len(dd1) >= 30 and len(dh4) >= 30 and len(dxs) >= 30:
                dh1 = d.dxy.h1[d.dxy.h1.index + pd.Timedelta(minutes=60) <= t_close].iloc[-300:]
                a_h1 = float(P.atr(dh1, cfg.atr_period).iloc[-1]) if len(dh1) > cfg.atr_period else float("nan")
                loc = dxs.iloc[-9 * self.per_day:]
                m = len(loc) - 1
                dpools = P.prev_session_pools(loc, m) + P.prev_week_pools(loc, m) + P.session_pools(loc, m)
                s.dxy_bias, s.dxy_B = BI.compute_dollar_bias(valid=True, d1=dd1, h4=dh4, price=float(dxs["mid_close"].iloc[-1]),
                                                             tier_a_pools=dpools, atr_h1=a_h1, cfg=cfg)
            else:
                s.dxy_bias, s.dxy_B = BI.USD_FLAT_INVALID, 0.0
        if cross:
            # not contradicted: reject only when the proxy points opposite to the bias (flat/mixed legs pass) - owner may tighten
            opp = b4[0] != 0 and ((b4[0] > 0) != (s.bias.bias == BI.LONG))
            agrees = (not opp) and BI.direction_permitted(inst, s.bias.bias) and s.bias.bias != BI.FLAT
        else:
            agrees = BI.dollar_agrees(inst, s.bias.bias, s.dxy_bias, cfg.dxy_agree_mode) and BI.direction_permitted(inst, s.bias.bias)
        if s.bias.bias != BI.FLAT:
            direction = "long" if s.bias.bias == BI.LONG else "short"
            s.dol = TG.select_dol(price, direction, a_pools + self._swing_pools(i), atr_h1)
        if BI.g1_cascade_kill(b4[1]):
            s.killed = True
        return agrees

    # ---------------------------------------------------------------- main entry points
    def run(self, start=None, end=None) -> None:
        df = self.d.bars
        lo = 0 if start is None else int(df.index.searchsorted(pd.Timestamp(start, tz="UTC") if pd.Timestamp(start).tzinfo is None else pd.Timestamp(start)))
        hi = len(df) if end is None else int(df.index.searchsorted(pd.Timestamp(end, tz="UTC") if pd.Timestamp(end).tzinfo is None else pd.Timestamp(end)))
        m1 = self.d.m1
        m1i = self.d.m1_spread.index
        one = pd.Timedelta(minutes=1)
        for i in range(max(lo, 1), hi):
            a = df.index[i]
            if self.state in ("CONFIRMED", "PENDING", "IN_TRADE"):
                if m1 is not None:
                    for t, row in m1.loc[a: a + pd.Timedelta(minutes=self.bar_min) - one].iterrows():
                        if self.state not in ("CONFIRMED", "PENDING", "IN_TRADE"):
                            break
                        self.on_m1_close(t, i, row)
                else:
                    for t in m1i[(m1i >= a) & (m1i < a + pd.Timedelta(minutes=self.bar_min - 1))]:
                        self.on_m1_close(t, i)
            self.on_bar_close(i)

    def on_bar_close(self, i: int) -> None:
        d, cfg, inst = self.d, self.cfg, self.d.inst
        t0 = self.idx[i]
        t_close = t0 + pd.Timedelta(minutes=self.bar_min)
        t_last = t_close - pd.Timedelta(minutes=1)
        sd = pd.Timestamp(session_end_date(pd.DatetimeIndex([t_last]))[0])
        if self.sess is None or self.sess.date != sd:
            self._new_session(sd, t_close)
        s = self.sess
        # ---- Stage 0 / G1 ---------------------------------------------------------------------
        if self.kill_switch:
            self._reject("G1", t_close, "operator_kill_switch")
            self._cancel_order("kill_switch", t_close)
            return
        if s.killed:
            self._reject("G1", t_close, "rho_sign_flip_kill")
            self._cancel_order("rho_kill", t_close)
            return
        # ---- freeze at 02:00 NY (once per session; never recomputed) ----------------------------------
        if not s.froze:
            if t_close >= self.clock.bias_freeze_instant(sd):
                self._freeze(i, t_close)
                if s.killed:
                    self._reject("G1", t_close, "rho_sign_flip_kill")
                    return
            else:
                return
        st = self.clock.state(t_last)
        # ---- pending-order lifecycle first (works outside windows too) --------------------------------------
        self._check_halt(t_close)
        if s.dol is not None and not s.dol_touched and TG.dol_consumed(
                s.dol, "long" if s.bias.bias == BI.LONG else "short",
                float(d.bars["mid_high"].iloc[i]), float(d.bars["mid_low"].iloc[i])):
            s.dol_touched = True
        if self.state == "PENDING":
            self._manage_pending(i, t_close, t_last, st)
        if self.state == "IN_TRADE":
            if d.m1 is None and st.must_liquidate:
                self.events.append(dict(type="liquidate_all", inst=inst, bar_time=str(t_close)))
            return
        if self.state == "HALTED":
            self._reject("G9", t_close, self.ledger.halted(s.date, t_close, cfg) or "halted")
            return
        if st.phase != "active":
            return
        if not s.stage1_ok or self.state == "DORMANT":
            return
        if s.managing:
            self._reject("G9", t_close, "dol_exhausted_managing_only")
            return
        # ---- Stage 2 ---------------------------------------------------------------------------------
        if not st.g3_admissible:
            if self.state in ("SWEPT", "CONFIRMED"):
                pass          # state persists outside windows (Appendix A returns early); expiry is by bar index
            self._reject("G3", t_close, "outside_approved_window" if not st.blocked else f"blocked_{st.blocked[0]}",
                         dedupe=True)
            return
        only_pm = set(st.windows) == {"pm_sb"}
        if only_pm and s.morning_traded:
            self._reject("G3", t_close, "pm_sb_after_morning_trade")
            return
        phase = self._event_phase(t_last)
        if sd in d.blocked_sessions:
            self._reject("G4", t_close, "escalation_two_events_90min")
            return
        if phase in (EV.PRE, EV.IMPULSE, EV.SETTLING, EV.BLOCKED):
            self._reject("G4", t_close, f"event_{phase}")
            if phase == EV.PRE:
                self._cancel_order("event_blackout", t_close)
            return
        rho = self._rho(i)
        if np.isfinite(rho):
            exp = 1 if inst in BI.USD_BASE_PAIRS else -1
            if abs(rho) > cfg.rho_kill and np.sign(rho) != exp:
                s.killed = True
                self._reject("G1", t_close, "rho_sign_flip_kill", rho=rho)
                self._cancel_order("rho_kill", t_close)
                return
            if BI.decoupled(rho, cfg):
                self._reject("7.5", t_close, "decoupled", rho=rho)
                return
        # ---- Stages 3-6 --------------------------------------------------------------------------------
        if self.state in ("ARMED", "SWEPT"):
            self._stage3(i, t_close, st, phase)
        if self.state == "SWEPT":
            self._stage4(i, t_close, phase)
        if self.state == "CONFIRMED":
            self._try_place(i, t_close, t_last, st, phase)

    def on_m1_close(self, t: pd.Timestamp, i: int, row=None) -> None:
        """One M1 close.  With M1 bid/ask rows: simulate the entry fill and manage an open position (stops, ladder,
        16:55 liquidation, circuit breaker).  Always: spread monitor (§10.6) for CONFIRMED/PENDING setups."""
        if self.sess is None:
            return
        if row is not None and self.state == "PENDING" and self.order is not None:
            fp = simulate_entry_fill(self.order, row)
            if fp is not None:
                self._fill(t, i, row, fp)
                return
        if row is not None and self.state == "IN_TRADE" and self.position is not None:
            self._manage_position(t, i, row)
            return
        if self.state not in ("CONFIRMED", "PENDING"):
            return
        sp, sn = self._quote(t)
        if S.spread_lockout(sp, sn, self.cfg):
            self.lockout_until = t + pd.Timedelta(minutes=self.cfg.spread_lock_min)
            self.rej.add(self.d.inst, "G10", t, "spread_lockout", spread=sp, s_norm=sn)
            self._cancel_order("spread_lockout", t)
            return
        if self.lockout_until is not None and t < self.lockout_until:
            return
        if self.state == "PENDING" and self.order is not None:
            o = self.order
            e_lit, s_lit = S.order_prices(o.direction, o.entry, o.stop, sp)
            if not S.cost_gate(sp, e_lit, s_lit, sn, self.cfg.k_commission, self.cfg.f_conv_price_units, self.cfg):
                self.rej.add(self.d.inst, "G10", t, "cost_gate_cancel_pending", spread=sp, s_norm=sn)
                self._cancel_order("cost_gate", t, to_state="CONFIRMED")

    # ---------------------------------------------------------------- M4: fills and position management
    def _fill(self, t, i: int, row, fill_px: float) -> None:
        o, d = self.order, self.d
        spread = float(row["ask_close"] - row["bid_close"]) if "ask_close" in row else float(self.d.m1_spread.asof(t))
        atr = float(d.atr_s.iloc[min(i, len(d.atr_s) - 1)])
        self.position = Position(o, t, fill_px, spread, atr, self.cfg, self.rng, float(d.gbp_per_quote(t)),
                                 is_reentry=o.is_reentry, is_pm_sb=o.is_pm, config_hash=self.hash)
        self.events.append(dict(type="order_filled", inst=d.inst, bar_time=str(t), entry=fill_px, qty=o.qty))
        self.sess.open_trade = True
        self.sess.morning_traded = True
        self._log_state("IN_TRADE", "filled", t)
        ev = self.position.on_m1(t, row, same_bar_as_fill=True)
        self.events.extend(ev)
        if self.position.closed:
            self._on_closed(t, i)

    def _manage_position(self, t, i: int, row) -> None:
        st = self.clock.state(t)
        halted = self.ledger.halted(self.sess.date, t, self.cfg) is not None
        if st.assert_flat:
            self.events.append(dict(type="critical_fault", inst=self.d.inst, bar_time=str(t), reason="position_open_at_1700"))
        ev = self.position.on_m1(t, row, liquidate=st.must_liquidate or st.assert_flat, halt=halted)
        self.events.extend(ev)
        if self.position.closed:
            self._on_closed(t, i)

    def _on_closed(self, t, i: int) -> None:
        s, rec = self.sess, self.position.rec
        self.trades.append(rec)
        self.ledger.record(s.date, t, rec.realised_r)
        self.portfolio.positions.pop(self.d.inst, None)
        self.portfolio.directions.pop(self.d.inst, None)
        self.position = None
        self.order = None
        self.sweep = None
        s.open_trade = False
        if rec.realised_r < 0:
            s.stopouts += 1
            s.last_stop_pos = i
            if rec.is_pm_sb:
                s.pm_stopout = True
        self._log_state("ARMED", "closed_" + rec.exit_reason, t)
        self._check_halt(t)

    def _check_halt(self, t) -> None:
        """§12.8 circuit breaker: daily 2.0R / weekly 5.0R realised.  A weekly halt persists into later sessions of the
        same week (ledger keyed by the NY week anchored Sun 17:00 - equivalent to a Monday 00:00 reset because no
        trading window opens before Monday 02:00)."""
        h = self.ledger.halted(self.sess.date, t, self.cfg)
        if h is None or self.state == "HALTED":
            return
        key = (h, self.ledger.week_key(t) if h == "weekly_halt" else self.sess.date)
        if key not in self.sess.halt_logged:
            self.sess.halt_logged.add(key)
            self.events.append(dict(type="circuit_breaker", inst=self.d.inst, bar_time=str(t), trigger=h,
                                    config_hash=self.hash))
            if self.eng is not None:
                self.eng.circuit_breaker(h, 0.0, "halted")
        if self.state == "PENDING":
            self._cancel_order(h, t)
        if self.state != "IN_TRADE":
            self._log_state("HALTED", h, t)

    # ---------------------------------------------------------------- stage helpers
    def _new_session(self, sd: pd.Timestamp, t) -> None:
        if self.state in ("PENDING",):
            self._cancel_order("session_rollover", t)
        self.sess = Sess(date=sd)
        self.sweep = self.dsp = self.dsp_local = None
        self.lockout_until = None
        self.state = "DORMANT"

    def _event_phase(self, t_last: pd.Timestamp) -> str:
        if self.d.event_phase is None:
            return EV.NORMAL
        v = self.d.event_phase.asof(t_last)
        return EV.NORMAL if pd.isna(v) else v

    def _rho(self, i: int) -> float:
        if self.d.dxy is None or i < 61 or self.d.inst in BI.CROSS_PROXY:      # crosses have no USD-leg correlation test
            return float("nan")
        loc = self.d.bars["mid_close"].iloc[i - 80: i + 1]
        dx = self.d.dxy.s["mid_close"]
        dx = dx[dx.index.isin(loc.index)]
        return BI.rolling_rho(loc, dx, 60)

    def _bias_dir(self) -> str:
        return "long" if self.sess.bias.bias == BI.LONG else "short"

    def _cancel_order(self, reason: str, t, to_state: str = "ARMED") -> None:
        if self.state == "PENDING" and self.order is not None:
            self.events.append(dict(type="order_cancelled", inst=self.d.inst, bar_time=str(t), reason=reason))
            self.portfolio.positions.pop(self.d.inst, None)
            self.order = None
            self._log_state(to_state, reason, t)

    def _manage_pending(self, i: int, t_close, t_last, st) -> None:
        o, d = self.order, self.d
        r = d.bars.iloc[i]
        sp, sn = self._quote(t_last)
        e_lit, s_lit = S.order_prices(o.direction, o.entry, o.stop, sp)
        gate_ok = S.cost_gate(sp, e_lit, s_lit, sn, self.cfg.k_commission, self.cfg.f_conv_price_units, self.cfg)
        lock = self.lockout_until is not None and t_last < self.lockout_until
        sim = d.m1 is not None            # fills come from the M1 bid/ask simulator, not from TF_s mid
        new, why = LC.pending_fate(
            LC.PendingOrder(o.direction, o.entry, o.placed_pos), pos=i, bar_close=float(r.mid_close),
            low=float('inf') if sim else float(r.mid_low), high=float('-inf') if sim else float(r.mid_high), array_far_edge=o.far_edge, dol_price=o.dol, in_window=bool(st.g3_admissible),
            cost_gate_ok=bool(gate_ok), spread_lockout=bool(lock), flat_deadline=st.phase != "active",
            kill_switch=self.kill_switch, order_expiry=self.cfg.order_expiry)
        if new == "IN_TRADE":
            self.events.append(dict(type="order_filled", inst=d.inst, bar_time=str(t_close), entry=o.entry, qty=o.qty))
            self.sess.open_trade = True
            self.sess.morning_traded = True
            self._log_state("IN_TRADE", "filled", t_close)
        elif new != "PENDING":
            self.events.append(dict(type="order_cancelled", inst=d.inst, bar_time=str(t_close), reason=why))
            self.portfolio.positions.pop(d.inst, None)
            self.order = None
            if why in ("expired_stale", "adverse_body_close", "dol_consumed", "window_closed", "1530_cancel"):
                self.rej.add(d.inst, "G10" if why == "cost_gate_cancel" else "lifecycle", t_close, why)
            self._log_state(new, why, t_close)

    def notify_stopout(self, bar_pos: int, t, r_multiple: float = -1.0) -> None:
        """M4 hook: a trade of this instrument was stopped out (enables the single 0.5x re-entry, §12.6)."""
        s = self.sess
        s.open_trade = False
        s.stopouts += 1
        s.last_stop_pos = bar_pos
        self.ledger.record(s.date, t, r_multiple)
        self.portfolio.positions.pop(self.d.inst, None)
        self._log_state("ARMED", "stopped_out", t)

    # ---------------------------------------------------------------- stage 3
    def _pool_candidates(self, i: int) -> list[P.Pool]:
        s = self.sess
        # London session pool appears once its window has closed
        pools = list(self.extra_pools)
        ny_min = int(to_ny(pd.DatetimeIndex([self.idx[i]]))[0].hour * 60 + to_ny(pd.DatetimeIndex([self.idx[i]]))[0].minute)
        if not s.london_done and 300 <= ny_min < 600:
            s.a_pools = self._unconsumed(self._a_pools_at(i), i)
            s.london_done = True
        pools += s.a_pools + self._swing_pools(i)
        return pools

    def _sweeps(self, i: int, direction: str, window_ok: bool) -> list[S.Sweep]:
        loc, atr, w0 = self._local(i)
        a15 = float(self.d.atr15_at[i])
        if not np.isfinite(a15):
            return []
        pools = self._pool_candidates(i)
        h, l, c = (loc[f"mid_{x}"].to_numpy() for x in ("high", "low", "close"))
        n = len(loc) - 1
        side = "high" if direction == "short" else "low"
        out = []
        for p in pools:
            if p.side != side or p.formed_pos - w0 >= n:
                continue
            L = p.price
            rmax = h[max(0, n - self.cfg.n_sweep): n + 1].max()
            rmin = l[max(0, n - self.cfg.n_sweep): n + 1].min()
            if side == "high" and not (c[n] < L < rmax):
                continue
            if side == "low" and not (c[n] > L > rmin):
                continue
            q = p
            if p.tier == "C":
                q = self._classify_b(i, p)
            lp = replace(q, formed_pos=max(0, q.formed_pos - w0))
            for sw in S.detect_sweeps(loc, atr, [lp], direction, n, a15, self.cfg, window_ok):
                out.append(replace(sw, pool=q, start_pos=sw.start_pos + w0, pos=sw.pos + w0, extreme_pos=sw.extreme_pos + w0,
                                   expiry_pos=sw.expiry_pos + w0))
        return out

    def _stage3(self, i: int, t_close, st, phase) -> None:
        direction = self._bias_dir()
        found = S.resolve_sweeps(self._sweeps(i, direction, True))
        opp = S.resolve_sweeps(self._sweeps(i, "short" if direction == "long" else "long", True))
        if found is not None and opp is not None and abs(found.pos - opp.pos) <= 6:
            self._reject("G5", t_close, "rotational_both_discarded", dedupe=False)
            self.sweep = None
            self._log_state("ARMED", "rotational", t_close)
            return
        if found is not None and (self.sweep is None or found.pos > self.sweep.pos):
            self.sweep = found
            self.dsp = None
            self._log_state("SWEPT", f"sweep_tier_{found.tier}", t_close)
            if self._cur is not None:
                self._cur.update(final_state="SWEPT", final_trigger="replaced_by_later_sweep", final_time=self._ny(t_close))
            self._cur = dict(inst=self.d.inst, tf=self.d.tf_s, session=str(self.sess.date.date()), direction=found.direction,
                             pool_tier=found.tier, pool_label=found.pool.label, pool_price=float(found.pool.price),
                             sweep_bar_close_ny=self._bar_close_ny(found.pos), sweep_extreme=float(found.extreme),
                             seen_ny=self._ny(t_close), displacement=None, arrays=None, selected=None, final_state=None)
            self.setup_log.append(self._cur)

    # ---------------------------------------------------------------- stage 4
    def _stage4(self, i: int, t_close, phase) -> None:
        sw, cfg = self.sweep, self.cfg
        short = sw.direction == "short"
        loc, atr, w0 = self._local(i, back=max(200, i - sw.start_pos + 5))
        n = len(loc) - 1
        # thesis dead if the sweep extreme was traded through after the sweep bar
        seg = loc.iloc[max(0, sw.pos - w0 + 1):]
        if len(seg) and ((seg["mid_high"].max() > sw.extreme) if short else (seg["mid_low"].min() < sw.extreme)):
            self._reject("G6", t_close, "sweep_extreme_violated", dedupe=False)
            self.sweep = None
            self._log_state("ARMED", "extreme_violated", t_close)
            return
        nxt, consume = LC.swept_step(i, sw.expiry_pos, False)
        if nxt == "ARMED":
            self._reject("G6", t_close, "displacement_expired", dedupe=False)
            self.sweep = None
            self._log_state("ARMED", "swept_expired", t_close)
            return
        swl = replace(sw, start_pos=sw.start_pos - w0, pos=sw.pos - w0, extreme_pos=sw.extreme_pos - w0,
                      expiry_pos=sw.expiry_pos - w0)
        dsp = S.detect_displacement(loc, atr, swl, cfg)
        if dsp is None:
            return
        self.dsp, self.dsp_local = dsp, (loc, atr, w0, swl)
        self.confirmed_pos = i
        # environment (§9.3)
        price = float(self.d.bars["mid_close"].iloc[i])
        dol = self.sess.dol
        e_d = S.efficiency(loc, dsp.a, dsp.b)
        arrays = self._htf_arrays(t_close)
        pools = self._unconsumed(self.sess.a_pools, i) + self._swing_pools(i)
        k = TG.count_opposing_arrays(arrays, sw.direction, price, dol.level, "H1")
        p_ = TG.count_opposing_pools(pools, price, dol.level)
        self.env = S.classify_environment(e_d, k, p_, self._dxy_alignment(dsp, w0, sw.direction), cfg)
        self.e_d = e_d
        self.k, self.p = k, p_
        if self._cur is not None:
            self._cur["displacement"] = dict(kind=dsp.d1, detect_bar_close_ny=self._bar_close_ny(dsp.detect_pos + w0),
                                             leg_start_ny=self._ny(self.idx[w0 + dsp.a]), leg_end_ny=self._ny(self.idx[w0 + dsp.b]),
                                             sweep_extreme=float(dsp.sweep_extreme), terminal_extreme=float(dsp.terminal_extreme),
                                             eq_d=float(S.eq_d(dsp)), n_gaps=len(dsp.gaps))
        self._log_state("CONFIRMED", "displacement_" + dsp.d1, t_close)

    def _dxy_alignment(self, dsp, w0: int, direction: str) -> int:
        if self.d.dxy is None:
            return 0
        t_a, t_b = self.idx[w0 + dsp.a], self.idx[w0 + dsp.b]
        dx = self.d.dxy.s["mid_close"]
        try:
            move = float(dx.asof(t_b) - dx.asof(t_a))
        except Exception:
            return 0
        if not np.isfinite(move) or move == 0:
            return 0
        need = BI.required_dollar_direction(self.d.inst, BI.LONG if direction == "long" else BI.SHORT)
        return 1 if (move > 0) == (need == BI.USD_UP) else -1

    # ---------------------------------------------------------------- stages 5-7
    def _try_place(self, i: int, t_close, t_last, st, phase) -> None:
        d, cfg, s, inst = self.d, self.cfg, self.sess, self.d.inst
        sw, dsp = self.sweep, self.dsp
        loc, atr, w0, swl = self.dsp_local
        direction = sw.direction
        # lifetime of a CONFIRMED setup (retry window) = order_expiry bars
        if i - self.confirmed_pos >= cfg.order_expiry:
            self._reject("G10", t_close, "array_stale_lifetime_elapsed", dedupe=False)
            self.sweep = None
            self._log_state("ARMED", "confirmed_lifetime_elapsed", t_close)
            return
        gates = {"G1": True, "G2": True, "G3": True, "G4": True, "G5": True, "G6": True}
        if self._phase_is_reengage(phase) and self.d.calm is not None:
            # re-engagement: the whole Stage 3-6 sequence must sit on calm bars (§7.4)
            ts = [self.idx[j] + pd.Timedelta(minutes=self.bar_min - 1) for j in range(sw.start_pos, i + 1)]
            if not all(bool(self.d.calm.asof(t)) for t in ts):
                self._reject("G4", t_close, "noncalm_bar_in_sequence", dedupe=False)
                self.sweep = None
                self._log_state("ARMED", "noncalm_sequence", t_close)
                return
        if self.lockout_until is not None and t_last < self.lockout_until:
            return
        # DOL (frozen, but re-selected if consumed)
        price = float(d.bars["mid_close"].iloc[i])
        dol = s.dol
        if TG.dol_consumed(dol, direction, float(d.bars["mid_high"].iloc[i]), float(d.bars["mid_low"].iloc[i])):
            pools = self._unconsumed(s.a_pools, i) + self._swing_pools(i)
            dol = TG.next_dol(price, direction, pools, float(d.atrh1_at[i]), dol)
            if dol is None:
                s.managing = True
                self._reject("G9", t_close, "dol_exhausted_managing_only", dedupe=False)
                self._log_state("MANAGING", "dol_exhausted", t_close)
                return
            s.dol = dol
        # PM silver bullet (§11.2, [E]): all conditions must hold
        pm = set(st.windows) == {"pm_sb"}
        if pm:
            why_pm = None
            if sw.tier == "C":
                why_pm = "pm_sb_tier_c_excluded"
            elif s.pm_stopout:
                why_pm = "pm_sb_no_reentry_after_stopout"
            elif s.dol_touched:
                why_pm = "pm_sb_dol_already_reached"
            elif s.orders_placed < 1:
                why_pm = "pm_sb_no_valid_am_setup"
            elif not self.clock.in_window(pd.DatetimeIndex([self.idx[sw.pos]]), "pm_sb")[0]:
                why_pm = "pm_sb_sequence_not_formed_in_window"
            if why_pm:
                self._reject("G3", t_close, why_pm, dedupe=False)
                self.sweep = None
                self._log_state("ARMED", why_pm, t_close)
                return
        # re-entry / one-trade-per-session handling (§12.6)
        size_mult_extra = 1.0
        if s.open_trade:
            return
        if s.stopouts >= 1:
            if s.pm_stopout:
                self._reject("G9", t_close, "reentry_after_pm_stopout", dedupe=False)
                return
            ok, m, why = TG.reentry_allowed(reentries_used=s.reentries_used, dol_unbreached=True, bias_unchanged=True,
                                            dollar_agrees=True, fresh_sequence_after_stop=sw.pos > s.last_stop_pos, g10_ok=True)
            if not ok:
                self._reject("G9", t_close, "reentry_" + "_".join(why), dedupe=False)
                return
            size_mult_extra = m
        # stage 5: entry array, G7, stop cap
        arrays = S.candidate_arrays(loc, atr, self.dsp, swl, cfg)
        atr_h1 = float(d.atrh1_at[i])
        sel, why, skipped = S.select_entry(arrays, self.dsp, atr_h1, cfg) if np.isfinite(atr_h1) else (None, "no_h1_atr", [])
        if self._cur is not None and self._cur.get("arrays") is None:
            self._cur["arrays"] = [dict(rank=x.rank, entry=float(x.entry), stop=float(x.stop), far_edge=float(x.far_edge)) for x in arrays]
            self._cur["g7_skipped"] = [dict(rank=rk, reason=rs) for rk, rs in skipped]
            self._cur["selected"] = None if sel is None else dict(rank=sel.rank, entry=float(sel.entry), stop=float(sel.stop), far_edge=float(sel.far_edge))
            self._cur["select_note"] = str(why)
        for rank, r in skipped:
            self._reject("G7", t_close, f"{rank}_{r}", dedupe=False)
        if sel is None:
            if why == "stop_too_wide":
                self._reject("G9", t_close, "stop_too_wide", dedupe=False)
                self.sweep = None
                self._log_state("ARMED", "stop_too_wide", t_close)
            return                              # wait for a lower-priority array / lifetime expiry
        gates["G7"] = True
        # literal prices, spread inside
        sp, sn = self._quote(t_last)
        if not np.isfinite(sp):
            self._reject("G10", t_close, "no_live_quote", dedupe=False)
            return
        e_lit, s_lit = S.order_prices(direction, sel.entry, sel.stop, sp)
        dol_lit = dol.level - sp / 2 if direction == "long" else dol.level + sp / 2      # target: bid for longs, ask for shorts
        R = abs(e_lit - s_lit)
        self.cost_samples.append(dict(bar_time=str(t_close), inst=inst, rank=sel.rank, R=float(R), spread=float(sp), s_norm=float(sn),
                                      entry=float(sel.entry), stop=float(sel.stop)))
        reward = (dol_lit - e_lit) if direction == "long" else (e_lit - dol_lit)
        rr = reward / R if R > 0 else 0.0
        if rr < cfg.min_rr:
            self._reject("G8", t_close, "rr_insufficient", rr=round(rr, 3), dedupe=False)
            self.sweep = None
            self._log_state("ARMED", "rr_insufficient", t_close)
            return
        gates["G8"] = True
        if not S.cost_gate(sp, e_lit, s_lit, sn, cfg.k_commission, cfg.f_conv_price_units, cfg):
            self._reject("G10", t_close, "cost_gate_deferred", spread=sp, s_norm=sn, R=R, cost_share=round((sp + cfg.k_commission + cfg.f_conv_price_units) / R, 4), dedupe=False)
            return                              # stays CONFIRMED, retried at the next M1/bar close
        gates["G10"] = True
        # stage 6: score
        c_share = (sp + cfg.k_commission + cfg.f_conv_price_units) / R
        windows = st.windows
        temporal = "silver_bullet" if ("london_sb" in windows or "ny_sb" in windows) else \
                   "macro" if ({"macro1", "macro2", "pm_sb"} & set(windows)) else "other"
        score = SC.conviction_score(
            tier=sw.tier, temporal=temporal, nesting=self._nesting(sel.entry, t_close),
            divergence=("absent" if s.b4[0] == 0 else "confirmed" if (s.b4[0] > 0) == (direction == "long") else "contradicted"),
            env=self.env, disp_atr=abs(dsp.sweep_extreme - dsp.terminal_extreme) / float(atr.iloc[dsp.detect_pos]),
            dol_tier=dol.tier, rr=rr, abs_bias=abs(s.bias.B), cost_share=c_share,
            path_obstructed=self._path_obstructed(sel.entry, dol.level, direction, atr_h1, t_close), cfg=cfg)
        self.last_score = score
        if not score.passes:
            self._reject("S6_score", t_close, "below_floor", score=score.total, floor=score.floor, dedupe=False)
            self.sweep = None
            self._log_state("ARMED", "score_below_floor", t_close)
            return
        # stage 7: size, halts, portfolio
        halted = self.ledger.halted(s.date, t_close, cfg)
        if halted:
            self._reject("G9", t_close, halted, dedupe=False)
            return
        mult = SC.size_multiplier(sw.tier, self.env) * size_mult_extra
        if self._phase_is_reengage(phase):
            mult *= 0.5
        if set(st.windows) == {"pm_sb"}:
            mult *= PM_SB_SIZE_MULT
        gpq = float(d.gbp_per_quote(t_last))
        risk_gbp = self.equity * cfg.base_risk_pct * mult
        r_price = R
        by_risk = risk_gbp / (r_price * gpq) if r_price * gpq > 0 else 0.0
        base_to_gbp = sel.entry * gpq
        by_cap = self.equity * cfg.max_leverage / base_to_gbp
        qty = min(by_risk, by_cap, self.portfolio.remaining_notional() / base_to_gbp)
        if qty < MIN_UNITS:
            self._reject("G9", t_close, "notional_exhausted_or_below_min", dedupe=False)
            return
        notional = qty * base_to_gbp
        blocked = self.portfolio.allows(inst, notional, t_close, direction)
        if blocked:
            self._reject("G9", t_close, blocked, dedupe=False)
            return
        gates["G9"] = True
        assert all(gates.get(g) for g in ("G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "G10")), gates
        lad = TG.build_ladder(sel.entry, sel.stop, dol.level, tier=sw.tier, env=self.env, score=score.total,
                              arrays=self._htf_arrays(t_close), atr_h1=atr_h1)
        lad = TG.apply_min_tranche(lad, qty, MIN_UNITS)
        self.order = Order(inst, direction, sel.entry, sel.stop, e_lit, s_lit, qty, i, sel.rank, sel.far_edge, dol.level,
                           score.total, sw.tier, self.env, lad, mult, notional, dict(gates), is_pm=pm, is_reentry=s.stopouts >= 1)
        self.portfolio.positions[inst] = notional
        self.portfolio.directions[inst] = direction
        s.orders_placed += 1
        if s.stopouts >= 1:
            s.reentries_used += 1
        self.events.append(dict(type="order_placed", inst=inst, bar_time=str(t_close), direction=direction, entry=sel.entry,
                                stop=sel.stop, qty=qty, score=score.total, tier=sw.tier, env=self.env, array=sel.rank,
                                rr=rr, config_hash=self.hash, gates=sorted(gates)))
        self._log_state("PENDING", "limit_placed", t_close)

    def _phase_is_reengage(self, phase: str) -> bool:
        return phase == EV.REENGAGE

    def _nesting(self, entry: float, t_close) -> str:
        arrays = self._htf_arrays(t_close)
        if any(a.tf in ("H4", "D1") and a.lo <= entry <= a.hi for a in arrays):
            return "h4_d1"
        if any(a.tf == "H1" and a.lo <= entry <= a.hi for a in arrays):
            return "h1"
        return "tf_s"

    def _path_obstructed(self, entry: float, dol: float, direction: str, atr_h1: float, t_close) -> bool:
        """Owner decision: an opposing H1+ array obstructs when its high-low range overlaps [entry, DOL]; distance from
        entry is irrelevant (no ATR proximity filter)."""
        return TG.count_opposing_arrays(self._htf_arrays(t_close), direction, entry, dol, "H1") > 0

cfg_lookback = 20
