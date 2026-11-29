"""DOL selection, K counting, exit ladder, stop management, re-entry and pyramiding rules (§9.3, §12).

Interpretations are marked "Interpretation:".  Spec bug noted: the pasted build_ladder sets
``sign = +1 if entry < stop else -1`` and labels +1 as long, which is backwards (a long has entry > stop);
this module uses sign = +1 for long = (entry > stop).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..config.params import EngineConfig
from . import primitives as P
from .scoring import runner_allowed

TF_RANK = {"M1": 1, "M5": 2, "M15": 3, "H1": 4, "H4": 5, "D1": 6, "W1": 7}
TIER_RANK = {"A": 3, "B": 2, "C": 1}
SD_MULTIPLES = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5)


# ================================ DOL ==================================================
@dataclass(frozen=True)
class DOL:
    level: float
    tier: str
    label: str
    members: tuple = ()


def select_dol(price: float, direction: str, pools: list[P.Pool], atr_h1: float,
               merge_atr: float = 0.20) -> DOL | None:
    """Nearest un-breached pool in the direction of the trade (smallest price distance, NOT tier rank).  Pools within
    merge_atr x ATR(H1) of each other (chained outward from the nearest) merge into one composite whose DOL level is the
    OUTER extreme.  Interpretation: composite tier = best tier among members.  ``pools`` must already exclude
    consumed pools."""
    long = direction == "long"
    side = "high" if long else "low"
    cand = sorted((p for p in pools if p.side == side and ((p.price > price) if long else (p.price < price))),
                  key=lambda p: abs(p.price - price))
    if not cand:
        return None
    tol = merge_atr * atr_h1 if np.isfinite(atr_h1) else 0.0
    cluster = [cand[0]]
    for p in cand[1:]:
        if abs(p.price - cluster[-1].price) <= tol:
            cluster.append(p)
        else:
            break
    prices = [p.price for p in cluster]
    level = max(prices) if long else min(prices)
    best = max(cluster, key=lambda p: TIER_RANK[p.tier])
    return DOL(float(level), best.tier, "+".join(sorted({p.label or p.tier for p in cluster})), tuple(prices))


def dol_consumed(dol: DOL, direction: str, high: float, low: float) -> bool:
    """Price traded beyond the DOL level."""
    return high > dol.level if direction == "long" else low < dol.level


def next_dol(price: float, direction: str, pools: list[P.Pool], atr_h1: float, consumed: DOL) -> DOL | None:
    """After consumption: next qualifying pool in the same direction.  None -> MANAGING state, trail only."""
    long = direction == "long"
    rest = [p for p in pools if ((p.price > consumed.level) if long else (p.price < consumed.level))]
    return select_dol(price, direction, rest, atr_h1)


# ================================ K counting ===============================================
@dataclass(frozen=True)
class PDArray:
    kind: str          # 'fvg' | 'ob' | 'inverted_fvg' | 'breaker'
    direction: str     # 'bull' | 'bear'
    lo: float
    hi: float
    tf: str
    filled: bool = False


def arrays_from_gaps(gaps: list[P.Gap], tf: str) -> list[PDArray]:
    """Live (not closed through) admissible gaps as PD arrays.  Order blocks / breakers have no builder yet."""
    return [PDArray("fvg", g.direction, g.lo, g.hi, tf, filled=g.through_pos is not None)
            for g in gaps if g.admissible]


def count_opposing_arrays(arrays: list[PDArray], direction: str, price: float, dol: float, min_tf: str = "H1") -> int:
    """K: un-filled opposing arrays at/above min_tf whose range overlaps the path price -> DOL.  Opposing a LONG
    displacement = bearish arrays.  Arrays behind price or beyond the DOL do not count."""
    opp = "bear" if direction == "long" else "bull"
    lo, hi = min(price, dol), max(price, dol)
    return sum(1 for a in arrays if a.direction == opp and not a.filled and TF_RANK[a.tf] >= TF_RANK[min_tf]
               and a.lo <= hi and a.hi >= lo)


def count_opposing_pools(pools: list[P.Pool], price: float, dol: float) -> int:
    """P: un-breached Tier A/B pools the trade must pass THROUGH (strictly between price and the DOL)."""
    lo, hi = min(price, dol), max(price, dol)
    return sum(1 for p in pools if p.tier in ("A", "B") and lo < p.price < hi)


# ================================ ladder ===================================================
def quadrants(entry: float, dol: float) -> dict[str, float]:
    return {"25": entry + 0.25 * (dol - entry), "50": entry + 0.5 * (dol - entry), "75": entry + 0.75 * (dol - entry)}


def sd_projections(a: float, b: float, multiples=SD_MULTIPLES) -> list[float]:
    """Project |A-B| forward from B in the trade direction at the given multiples (spec: -1.0 ... -3.5).
    Interpretation: A = origin of the sweep move, B = sweep extreme; the projection continues past B away from A,
    i.e. level = B - m x (B - A)."""
    return [b - m * (b - a) for m in multiples]


def confluent(level: float, pool_prices: list[float], arrays: list[PDArray], atr_h1: float, tol: float = 0.20) -> bool:
    """Valid only within tol x ATR(H1) of a discrete pool or HTF array (empty space is not a target)."""
    t = tol * atr_h1
    if any(abs(level - p) <= t for p in pool_prices):
        return True
    return any(a.lo - t <= level <= a.hi + t for a in arrays if TF_RANK[a.tf] >= TF_RANK["H1"])


def first_opposing_array(entry: float, dol: float, arrays: list[PDArray], direction: str, min_tf: str = "H1") -> float | None:
    """Near edge of the first opposing H1+ array strictly beyond entry on the path to the DOL."""
    long = direction == "long"
    opp = "bear" if long else "bull"
    edges = []
    for a in arrays:
        if a.direction != opp or a.filled or TF_RANK[a.tf] < TF_RANK[min_tf]:
            continue
        near = a.lo if long else a.hi
        if (entry < near <= dol) if long else (dol <= near < entry):
            edges.append(near)
    return (min(edges) if long else max(edges)) if edges else None


@dataclass(frozen=True)
class Ladder:
    tp1: float
    pct1: float
    tp2: float
    pct2: float
    runner: float | None
    pct_r: float
    merges: tuple = ()


def build_ladder(entry: float, stop: float, dol: float, *, tier: str, env: str, score: int,
                 arrays: list[PDArray] | None = None, pool_prices: list[float] | None = None,
                 sd_levels: list[float] | None = None, atr_h1: float = float("nan")) -> Ladder:
    arrays = arrays or []
    long = entry > stop
    sign = 1 if long else -1
    R = abs(entry - stop)
    direction = "long" if long else "short"
    q = quadrants(entry, dol)
    cands = [entry + sign * 2.0 * R, q["25"]]
    fa = first_opposing_array(entry, dol, arrays, direction)
    if fa is not None:
        cands.append(fa)
    tp1 = min(cands, key=lambda x: abs(x - entry))
    tp2 = q["50"]
    runner = None
    if runner_allowed(tier, env, score):
        opts = [dol]
        for s in (sd_levels or []):
            beyond = (s > tp2) if long else (s < tp2)
            if beyond and confluent(s, pool_prices or [], arrays, atr_h1):
                opts.append(s)
        runner = min(opts, key=lambda x: abs(x - entry))
    if runner is not None:
        return Ladder(tp1, 0.50, tp2, 0.25, runner, 0.25)
    return Ladder(tp1, 0.50, tp2, 0.50, None, 0.0)


def apply_min_tranche(ladder: Ladder, total_units: float, min_units: float) -> Ladder:
    """A tranche below the venue minimum merges into the preceding one (logged in ``merges``).  TP1 can't merge
    backwards; if it is too small the whole position is a single TP1 tranche."""
    p1, p2, pr = ladder.pct1, ladder.pct2, ladder.pct_r
    merges = list(ladder.merges)
    if ladder.runner is not None and pr * total_units < min_units:
        p2 += pr
        pr = 0.0
        merges.append("runner->tp2")
        runner = None
    else:
        runner = ladder.runner
    if p2 * total_units < min_units:
        p1 += p2
        p2 = 0.0
        merges.append("tp2->tp1")
    return Ladder(ladder.tp1, p1, ladder.tp2, p2, runner, pr, tuple(merges))


# ================================ stop management =============================================
def managed_stop(direction: str, entry: float, tp1: float, stop: float, tp1_filled: bool, tp2_filled: bool) -> float:
    """No adjustment before TP1; TP1 fill -> breakeven; TP2 fill -> TP1 level.  Never widened."""
    new = stop
    if tp2_filled:
        new = tp1
    elif tp1_filled:
        new = entry
    return _toward_profit(direction, stop, new)


def _toward_profit(direction: str, old: float, new: float) -> float:
    return max(old, new) if direction == "long" else min(old, new)


def validate_stop_move(direction: str, old: float, new: float) -> None:
    if (new < old) if direction == "long" else (new > old):
        raise ValueError(f"stop may only move toward profit: {old} -> {new} ({direction})")


# ================================ re-entry and pyramiding ====================================
def reentry_allowed(*, reentries_used: int, dol_unbreached: bool, bias_unchanged: bool, dollar_agrees: bool,
                    fresh_sequence_after_stop: bool, g10_ok: bool) -> tuple[bool, float, list[str]]:
    """§12.6: one re-entry per instrument per session at 0.5x size; all conditions must hold."""
    why = []
    if reentries_used >= 1:
        why.append("reentry_already_used")
    for ok, name in ((dol_unbreached, "dol_breached"), (bias_unchanged, "bias_changed"), (dollar_agrees, "dollar_disagrees"),
                     (fresh_sequence_after_stop, "no_fresh_sequence"), (g10_ok, "g10_failed")):
        if not ok:
            why.append(name)
    return (not why), 0.5, why


def pyramid_allowed(*, beyond_tp1: bool, fresh_same_direction_sequence: bool, aggregate_risk: float, original_risk: float,
                    has_own_stop: bool, fits_notional_budget: bool, additions_so_far: int, into_retracement: bool
                    ) -> tuple[bool, list[str]]:
    """§12.7: all conditions; at most two additions per trade; retracement entries only."""
    why = []
    checks = ((beyond_tp1, "not_beyond_tp1"), (fresh_same_direction_sequence, "no_fresh_sequence"),
              (aggregate_risk <= original_risk + 1e-12, "aggregate_risk_exceeds_original"), (has_own_stop, "no_own_stop"),
              (fits_notional_budget, "notional_budget"), (additions_so_far < 2, "max_two_additions"),
              (into_retracement, "extension_entry"))
    for ok, name in checks:
        if not ok:
            why.append(name)
    return (not why), why
