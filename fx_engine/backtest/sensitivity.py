"""Spread-sensitivity surface.

Two surfaces, both pure functions so they can be tested without market data:

``cost_pass_surface``   FEASIBILITY (counts only): fraction of G10 evaluations that pass the cost gate as the quoted spread is
                        scaled and a per-unit round-turn commission is added.  Input = ``Cascade.cost_samples``.
``reprice_surface``     R re-pricing of CLOSED trades under scaled spreads (needs fills; expectancy, so plumbing/diagnostic use
                        only until the arm amendment is signed).  ASSUMPTION: the same half-spread applies on entry and exit.
"""
from __future__ import annotations

from dataclasses import replace

from ..config.params import EngineConfig
from ..engine import stages as S


def cost_pass_surface(samples: list[dict], mults: list[float], commissions: list[float], cfg: EngineConfig | None = None) -> list[dict]:
    """Grid of pass rates.  R grows/shrinks with the spread because R is measured on literal prices (spread inside): the entry
    and stop each move by half the added spread, so R' = R + (m - 1) * spread."""
    cfg = cfg or EngineConfig()
    rows = []
    n = len(samples)
    for m in mults:
        for k in commissions:
            ok = 0
            for s in samples:
                sp = s["spread"] * m
                R = s["R"] + (m - 1.0) * s["spread"]
                if R > 0 and S.cost_gate(sp, R, 0.0,
                                         s["s_norm"] * m, k, cfg.f_conv_price_units, cfg):
                    ok += 1
            rows.append(dict(spread_mult=m, k_commission=k, n=n, passed=ok, pass_rate=(ok / n) if n else float("nan")))
    return rows


def reprice_surface(trades: list, mults: list[float]) -> list[dict]:
    """Re-price each closed trade with spread multiplier m: every fill is moved against the position by (m-1) * fill_spread / 2.
    Returns mean R net per multiplier (DIAGNOSTIC)."""
    rows = []
    for m in mults:
        rs = []
        for t in trades:
            sign = 1 if t.direction == "long" else -1
            half = (m - 1.0) * t.fill_spread / 2.0
            r_price = abs(t.entry_price - t.stop)
            if r_price <= 0 or not t.tranches:
                continue
            fill = t.entry_price + sign * half
            pnl = sum(q["qty"] * sign * ((q["price"] - sign * half) - fill) for q in t.tranches)
            rs.append(pnl / (t.qty * r_price))
        rows.append(dict(spread_mult=m, n=len(rs), mean_r=(sum(rs) / len(rs)) if rs else float("nan")))
    return rows
