"""Stages 3-5 building blocks: sweep (§8), displacement + efficiency + environment (§9), entry array, stop,
premium/discount gate G7, cost gate G10 (§10).  Pure functions over mid-price bar frames of TF_s; the state machine
(DORMANT/ARMED/SWEPT/CONFIRMED/PENDING) is M3.

Interpretations (spec silent) are marked "Interpretation:".  Not implemented: E4 breaker (definition thin), scoring.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config.params import EngineConfig
from . import primitives as P

TIER_RANK = {"A": 3, "B": 2, "C": 1}


# =============================== §8 sweep ===============================================
@dataclass(frozen=True)
class Sweep:
    pool: P.Pool
    direction: str           # trade direction expected: 'short' (buy-side pool swept) | 'long'
    start_pos: int           # first excursion bar
    pos: int                 # bar that closed back inside the pool (qualification bar)
    extreme: float           # max high / min low of the excursion bars
    extreme_pos: int
    excursion: float
    tier: str
    expiry_pos: int          # Stage 4 must complete by here


def detect_sweeps(df: pd.DataFrame, atr_s: pd.Series, pools: list[P.Pool], bias: str, i: int,
                  atr_m15_at: float, cfg: EngineConfig | None = None, window_ok: bool = True) -> list[Sweep]:
    """All pools qualifying as swept at the CLOSE of bar i.  ``bias`` in {'long','short'}; ``window_ok`` is S6
    (sweep timestamp inside an approved window, from SessionClock).  S5: buy-side sweep -> short only."""
    cfg = cfg or EngineConfig()
    if not window_ok or bias not in ("long", "short") or not np.isfinite(atr_s.iloc[i]):
        return []
    h, l, c = (df[f"mid_{x}"].to_numpy() for x in ("high", "low", "close"))
    a = float(atr_s.iloc[i])
    out: list[Sweep] = []
    for pool in pools:
        want_high = bias == "short"                 # S5
        if (pool.side == "high") != want_high or pool.formed_pos >= i:
            continue
        L = pool.price
        back = (lambda x: x < L) if pool.side == "high" else (lambda x: x > L)     # close back on origin side
        beyond = (lambda x: x >= L) if pool.side == "high" else (lambda x: x <= L)
        if not back(c[i]):
            continue
        # excursion start: contiguous run of closes still beyond L immediately before bar i, plus bar i itself
        e = i
        while e - 1 > pool.formed_pos and beyond(c[e - 1]):
            e -= 1
        seg_h, seg_l = h[e: i + 1], l[e: i + 1]
        ext = seg_h.max() if pool.side == "high" else seg_l.min()
        exc = (ext - L) if pool.side == "high" else (L - ext)
        if exc <= 0 or (i - e) > cfg.n_sweep:       # S4 (and a real excursion must exist)
            continue
        if not (cfg.delta_min * a <= exc <= cfg.delta_max * a):      # S2, S3
            continue
        # S1: not consumed BEFORE the excursion (0.05 x ATR(M15) beyond)
        if e - 1 > pool.formed_pos and P.pool_consumed_pos(pool, df.iloc[:e], atr_m15_at) is not None:
            continue
        ext_pos = e + int((np.argmax(seg_h) if pool.side == "high" else np.argmin(seg_l)))
        out.append(Sweep(pool, "short" if pool.side == "high" else "long", e, i, float(ext), ext_pos, float(exc),
                         pool.tier, i + cfg.n_conf))
    return out


def resolve_sweeps(sweeps: list[Sweep]) -> Sweep | None:
    """One excursion sweeping several pools: the highest tier governs (ties: most extreme excursion)."""
    if not sweeps:
        return None
    return max(sweeps, key=lambda s: (TIER_RANK[s.tier], s.excursion))


def is_rotational(a: Sweep, b: Sweep, window: int = 6) -> bool:
    """Opposite-direction sweeps within ``window`` bars -> both discarded."""
    return a.direction != b.direction and abs(a.pos - b.pos) <= window


# =============================== §9 displacement ===========================================
@dataclass(frozen=True)
class Displacement:
    direction: str            # trade direction
    a: int                    # leg start (the sweep extreme bar)
    b: int                    # leg terminal-extreme bar
    detect_pos: int           # bar at which D1-D3 first all held
    sweep_extreme: float
    terminal_extreme: float
    close_start: float
    close_end: float
    d1: str                   # 'bos' | 'cisd'
    gaps: tuple = ()


def efficiency(df: pd.DataFrame, a: int, b: int) -> float:
    """E_d = |close[b]-close[a]| / sum(high-low, a..b)."""
    rng = (df["mid_high"].to_numpy()[a: b + 1] - df["mid_low"].to_numpy()[a: b + 1]).sum()
    return float(abs(df["mid_close"].iloc[b] - df["mid_close"].iloc[a]) / rng) if rng > 0 else 0.0


def detect_displacement(df: pd.DataFrame, atr_s: pd.Series, sweep: Sweep, cfg: EngineConfig | None = None) -> Displacement | None:
    """First bar b in (sweep.pos, sweep.expiry_pos] at which, by the SAME leg, D1 (body-close BOS of the most recent
    opposing confirmed swing, or a CISD), D2 (leg range >= disp_min_atr x ATR) and D3 (>=1 qualifying inefficiency
    inside the leg) all hold.  Interpretation: BOS swing = most recent opposing swing confirmed by bar b that formed
    BEFORE the sweep extreme; leg runs from the sweep-extreme bar to the lowest-low (short) / highest-high (long)
    bar so far; "inside the leg" = the 3-bar pattern lies wholly after the extreme bar.  Interpretation: if any bar
    after the sweep trades beyond the sweep extreme before D1-D3 hold, the setup is dead (None) - the sweep extreme is
    where the thesis is wrong (§10.2)."""
    cfg = cfg or EngineConfig()
    short = sweep.direction == "short"
    o_, h, l, c = (df[f"mid_{x}"].to_numpy() for x in ("open", "high", "low", "close"))
    cd = P.cisd(df)
    cis = cd["bear" if short else "bull"].to_numpy()
    gaps_all = P.inefficiencies(df, atr_s, cfg.req_gap_min, cfg.inversion_conf)
    want = "bear" if short else "bull"
    last = min(sweep.expiry_pos, len(df) - 1)
    sw_all = P.swings(df, cfg.swing_fractal_k)      # a swing with confirm_pos <= b uses only bars <= b
    for b in range(sweep.pos + 1, last + 1):
        # thesis invalidated: price traded beyond the sweep extreme before D1-D3 completed (the stop would be hit)
        if (h[b] > sweep.extreme) if short else (l[b] < sweep.extreme):
            return None
        sw = sw_all[sw_all["confirm_pos"] <= b]
        opp = sw[(sw["kind"] == ("low" if short else "high")) & (sw["pos"] < sweep.extreme_pos)]
        bos = False
        if len(opp):
            lvl = opp.sort_values("pos").iloc[-1]["price"]
            bos = (c[b] < lvl) if short else (c[b] > lvl)
        d1 = "bos" if bos else ("cisd" if cis[sweep.extreme_pos: b + 1].any() else None)   # CISD within the leg
        if d1 is None:
            continue
        seg = slice(sweep.extreme_pos, b + 1)
        term_pos = sweep.extreme_pos + int(np.argmin(l[seg]) if short else np.argmax(h[seg]))
        term = l[term_pos] if short else h[term_pos]
        leg = (sweep.extreme - term) if short else (term - sweep.extreme)
        if not (np.isfinite(atr_s.iloc[b]) and leg >= cfg.disp_min_atr * atr_s.iloc[b]):          # D2
            continue
        gaps = tuple(g for g in gaps_all if g.direction == want and g.admissible
                     and g.pos - 2 >= sweep.extreme_pos and g.pos <= b)
        if not gaps:                                                                              # D3
            continue
        return Displacement(sweep.direction, sweep.extreme_pos, term_pos, b, sweep.extreme, float(term),
                            float(c[sweep.extreme_pos]), float(c[term_pos]), d1, gaps)
    return None


def classify_environment(e_d: float, k_arrays: int, p_pools: int, dxy: int, cfg: EngineConfig | None = None) -> str:
    """§9.3.  dxy: +1 aligned with the trade, -1 opposed, 0 neutral/unknown.  K, P counted by the caller."""
    cfg = cfg or EngineConfig()
    obstruction = k_arrays + p_pools
    if obstruction <= 1 and e_d >= cfg.eff_lrlr and dxy > 0:
        return "LRLR"
    if obstruction >= 3 or e_d < cfg.eff_hrlr or dxy < 0:
        return "HRLR"
    return "NEUTRAL"


def count_opposing_pools(pools: list[P.Pool], direction: str, price: float, dol: float) -> int:
    """P: un-breached opposing Tier A/B pools strictly between price and the DOL.  Opposing a short = lows
    below price (targets side) ... Interpretation: pools lying on the path from price to DOL, i.e. between them."""
    lo, hi = min(price, dol), max(price, dol)
    return sum(1 for p in pools if p.tier in ("A", "B") and lo < p.price < hi)


# =============================== §10 entry array, stop, G7, G10 ==============================
@dataclass(frozen=True)
class EntryArray:
    rank: str            # E1 | E2 | E3
    entry: float         # mid price
    stop: float          # mid price (structural)
    far_edge: float
    note: str = ""


def eq_d(dsp: Displacement) -> float:
    return (dsp.sweep_extreme + dsp.terminal_extreme) / 2.0


def g7_ok(direction: str, entry: float, dsp: Displacement) -> bool:
    """Long entry must be <= EQ_d (discount); short >= EQ_d (premium).  Absolute."""
    return entry <= eq_d(dsp) if direction == "long" else entry >= eq_d(dsp)


def _stop(direction: str, far_edge: float, sweep_extreme: float, atr_s: float, cfg: EngineConfig) -> float:
    buf = cfg.stop_buffer * atr_s
    if direction == "short":
        s = far_edge + buf
        return max(s, sweep_extreme + buf) if far_edge < sweep_extreme else s
    s = far_edge - buf
    return min(s, sweep_extreme - buf) if far_edge > sweep_extreme else s


def candidate_arrays(df: pd.DataFrame, atr_s: pd.Series, dsp: Displacement, sweep: Sweep,
                     cfg: EngineConfig | None = None) -> list[EntryArray]:
    """E1 qualifying FVG (CE), E2 order block (range midpoint), E3 inverted FVG (CE).  E4 breaker: not implemented.
    Interpretation: E2 = last opposite-colour close at or before the leg-start bar (within the excursion);
    E3 = gaps of the OPPOSITE direction inverted by bars inside the leg.  Ordered by rank then nearest-to-leg-start."""
    cfg = cfg or EngineConfig()
    short = dsp.direction == "short"
    a = float(atr_s.iloc[dsp.detect_pos])
    out: list[EntryArray] = []
    for g in dsp.gaps:                                   # E1
        far = g.hi if short else g.lo
        out.append(EntryArray("E1", g.ce, _stop(dsp.direction, far, dsp.sweep_extreme, a, cfg), far, "fvg"))
    o_, c = df["mid_open"].to_numpy(), df["mid_close"].to_numpy()
    for j in range(dsp.a, max(dsp.a - 6, -1), -1):       # E2: scan back from the leg start
        if (c[j] > o_[j]) if short else (c[j] < o_[j]):
            hi, lo = df["mid_high"].iloc[j], df["mid_low"].iloc[j]
            far = hi if short else lo
            out.append(EntryArray("E2", float((hi + lo) / 2), _stop(dsp.direction, far, dsp.sweep_extreme, a, cfg), float(far), "ob"))
            break
    opp = "bull" if short else "bear"                    # E3
    for g in P.inefficiencies(df.iloc[: dsp.detect_pos + 1], atr_s.iloc[: dsp.detect_pos + 1], cfg.req_gap_min, cfg.inversion_conf):
        if g.direction == opp and g.admissible and g.inverted_pos is not None and dsp.a < g.inverted_pos <= dsp.detect_pos:
            far = g.hi if short else g.lo
            out.append(EntryArray("E3", g.ce, _stop(dsp.direction, far, dsp.sweep_extreme, a, cfg), far, "inverted_fvg"))
    out.sort(key=lambda x: x.rank)
    return out


def select_entry(arrays: list[EntryArray], dsp: Displacement, atr_h1: float, cfg: EngineConfig | None = None):
    """Highest-ranked array that is (a) in the correct half (G7) and (b) within max stop (1.0 x ATR(H1)).
    A stop-too-wide array is a REJECTION of the trade (spec: reject entirely, never tighten) -> returns
    (None, 'stop_too_wide').  An array failing only G7 is skipped in favour of a lower-priority one."""
    cfg = cfg or EngineConfig()
    skipped = []
    for ar in arrays:
        if not g7_ok(dsp.direction, ar.entry, dsp):
            skipped.append((ar.rank, "g7_chasing"))
            continue
        if abs(ar.entry - ar.stop) > cfg.max_stop_atr_h1 * atr_h1:
            return None, "stop_too_wide", skipped
        return ar, "ok", skipped
    return None, "no_admissible_array", skipped


def order_prices(direction: str, entry_mid: float, stop_mid: float, spread: float) -> tuple[float, float]:
    """Literal order prices with the spread inside (§10.6): long buys at the ask and stops at the bid; short sells at
    the bid and stops at the ask.  Interpretation: half-spread either side of the mid levels."""
    h = spread / 2.0
    return (entry_mid + h, stop_mid - h) if direction == "long" else (entry_mid - h, stop_mid + h)


def cost_gate(spread: float, entry_lit: float, stop_lit: float, s_norm_now: float, k_c: float = 0.0,
              f_conv: float = 0.0, cfg: EngineConfig | None = None) -> bool:
    """G10: (spread + k_c + f_conv) / R <= spread_gate_pct AND spread <= spread_rel_max x s_norm.  NaN s_norm fails."""
    cfg = cfg or EngineConfig()
    R = abs(entry_lit - stop_lit)
    if R <= 0 or not np.isfinite(s_norm_now):
        return False
    return ((spread + k_c + f_conv) / R <= cfg.spread_gate_pct) and (spread <= cfg.spread_rel_max * s_norm_now)


def spread_lockout(spread: float, s_norm_now: float, cfg: EngineConfig | None = None) -> bool:
    cfg = cfg or EngineConfig()
    return bool(np.isfinite(s_norm_now) and spread > cfg.spread_spike_mult * s_norm_now)
