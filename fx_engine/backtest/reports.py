"""Performance report over closed trades (spec 15.4).  The 15.4 field list was not available when this was written: this is the
generic set (counts, R distribution, drawdown in R, breakdowns, costs) and is easy to extend once 15.4 is pasted.

All results are in R unless stated.  Call on diagnostic windows / synthetic data for plumbing; full-history use needs the owner's
arm amendment first (spec 15.6: arms are never used to select among variants)."""
from __future__ import annotations

import math
from collections import Counter, defaultdict

import pandas as pd


def _max_drawdown(rs: list[float]) -> float:
    peak = cum = dd = 0.0
    for r in rs:
        cum += r
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
    return dd


def performance_report(trades: list, *, include_expectancy: bool = True) -> dict:
    """``trades`` = list of TradeRecord.  ``include_expectancy=False`` returns counts and cost fields only (for feasibility-only use)."""
    n = len(trades)
    out: dict = dict(n_trades=n)
    if n == 0:
        return out
    ts = sorted(trades, key=lambda t: t.entry_time)
    out["by_exit_reason"] = dict(Counter(t.exit_reason for t in ts))
    out["by_tier"] = dict(Counter(t.tier for t in ts))
    out["by_array"] = dict(Counter(t.array for t in ts))
    out["by_instrument"] = dict(Counter(t.inst for t in ts))
    out["mean_fill_spread"] = sum(t.fill_spread for t in ts) / n
    out["mean_slippage"] = sum(t.slippage for t in ts) / n
    out["n_reentry"] = sum(1 for t in ts if t.is_reentry)
    out["n_pm_sb"] = sum(1 for t in ts if t.is_pm_sb)
    if include_expectancy:
        rs = [t.realised_r for t in ts]
        wins = [r for r in rs if r > 0]
        losses = [r for r in rs if r < 0]
        out.update(
            win_rate=len(wins) / n,
            expectancy_r=sum(rs) / n,
            total_r=sum(rs),
            avg_win_r=(sum(wins) / len(wins)) if wins else 0.0,
            avg_loss_r=(sum(losses) / len(losses)) if losses else 0.0,
            profit_factor=(sum(wins) / -sum(losses)) if losses else math.inf,
            max_drawdown_r=_max_drawdown(rs),
            worst_r=min(rs), best_r=max(rs),
            pnl_gbp=sum(t.pnl_gbp for t in ts),
        )
        streak = best = 0
        for r in rs:
            streak = streak + 1 if r < 0 else 0
            best = max(best, streak)
        out["longest_losing_streak"] = best
    return out


def trades_frame(trades: list) -> pd.DataFrame:
    return pd.DataFrame([t.to_dict() for t in trades])


def funnel_report(setup_log: list[dict]) -> dict:
    """Per-setup outcome counts from ``Cascade.setup_log`` (feasibility only: no P&L)."""
    c: Counter = Counter()
    for s in setup_log:
        c["sweeps"] += 1
        if s.get("displacement"):
            c["confirmed"] += 1
        if s.get("selected"):
            c["array_selected"] += 1
        c["final:" + str(s.get("final_state")) + "/" + str(s.get("final_trigger"))] += 1
    return dict(c)
