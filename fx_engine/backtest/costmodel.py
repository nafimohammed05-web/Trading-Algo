"""V1 cost-model test: no mid fills.  Every fill must be on the side of the book it trades on.

Long entry fills at the ASK, short entry at the BID; exits (stop, targets, flat) fill on the opposite side.  A fill priced
at the mid, or on the wrong side, is a violation.  Checked against the M1 bid/ask bars the fills were simulated on.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Violation:
    inst: str
    entry_time: str
    leg: str            # 'entry' or tranche name
    price: float
    why: str


def _row_at(m1: pd.DataFrame, t) -> pd.Series | None:
    ts = pd.Timestamp(t)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    ts = ts.floor("min")
    return m1.loc[ts] if ts in m1.index else None


def check_no_mid_fills(trades: list, m1: pd.DataFrame, *, tol: float = 1e-9, max_slip_by_trade: dict | None = None) -> list[Violation]:
    """Return the list of violations (empty = V1 cost-model test passes).

    Entry: price within the entry-side [low, high] of the fill bar and not at/below the mid (long) / at/above the mid (short)
    unless the spread is zero.  Exit tranche: within the exit-side [low - slippage allowance, high] of its bar and on the
    correct side of the mid.  ``max_slip_by_trade`` maps entry_time -> allowed adverse slippage (price units)."""
    out: list[Violation] = []
    for tr in trades:
        long = tr.direction == "long"
        slip = (max_slip_by_trade or {}).get(tr.entry_time, 0.0)
        row = _row_at(m1, tr.entry_time)
        if row is None:
            out.append(Violation(tr.inst, tr.entry_time, "entry", tr.entry_price, "no M1 bar at fill time"))
            continue
        side = "ask" if long else "bid"
        lo, hi = row[f"{side}_low"], row[f"{side}_high"]
        mid_lo = (row["ask_low"] + row["bid_low"]) / 2
        mid_hi = (row["ask_high"] + row["bid_high"]) / 2
        if not (lo - tol <= tr.entry_price <= hi + tol):
            out.append(Violation(tr.inst, tr.entry_time, "entry", tr.entry_price, f"outside {side} range [{lo}, {hi}]"))
        elif long and tr.entry_price <= mid_lo + tol and row["ask_low"] != row["bid_low"]:
            out.append(Violation(tr.inst, tr.entry_time, "entry", tr.entry_price, "long entry at or below mid"))
        elif (not long) and tr.entry_price >= mid_hi - tol and row["ask_high"] != row["bid_high"]:
            out.append(Violation(tr.inst, tr.entry_time, "entry", tr.entry_price, "short entry at or above mid"))
        for q in tr.tranches:
            r = _row_at(m1, q["time"])
            if r is None:
                out.append(Violation(tr.inst, tr.entry_time, q["name"], q["price"], "no M1 bar at exit time"))
                continue
            xs = "bid" if long else "ask"
            # adverse slippage moves a stop/market exit BEYOND the bar: below the bid low (long), above the ask high (short)
            lo = r[f"{xs}_low"] - (slip if long else 0.0) - tol
            hi = r[f"{xs}_high"] + (0.0 if long else slip) + tol
            if not (lo <= q["price"] <= hi):
                out.append(Violation(tr.inst, tr.entry_time, q["name"], q["price"], f"outside {xs} range [{lo}, {hi}]"))
    return out
