"""Bias engine (§6, Appendix A.2): B1..B6, composite bias, standalone dollar bias B_usd, dollar agreement.

Computed ONCE at the 02:00 NY freeze from CLOSED bars only (`closed_bars` enforces this for the anchored timeframes).
Interpretations are marked "Interpretation:" and listed in docs/spec-excerpts-v2.0.md notes.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config.params import EngineConfig
from ..data.timeutil import anchored_bar_start
from . import primitives as P

LONG, SHORT, FLAT = "LONG", "SHORT", "FLAT"
USD_UP, USD_DOWN, USD_FLAT, USD_FLAT_INVALID = "USD_UP", "USD_DOWN", "USD_FLAT", "USD_FLAT_INVALID"
USD_BASE_PAIRS = {"USDJPY", "USDCHF", "USDCAD"}
W_WEEKLY = 0.0        # [C] pinned to zero until corpus validation (§6.6, §18)


# ---- causal frames -------------------------------------------------------------------------
def closed_bars(df: pd.DataFrame, tf: str, t: pd.Timestamp) -> pd.DataFrame:
    """Bars of an anchored timeframe (H4/D1/W1) that are fully CLOSED at instant t: everything that started before
    the bar currently in progress."""
    cur = anchored_bar_start(pd.DatetimeIndex([t]), tf)[0]
    return df[df.index < cur]


# ---- dealing range ------------------------------------------------------------------------
@dataclass(frozen=True)
class DealingRange:
    high: float
    low: float
    eq: float


def dealing_range(df: pd.DataFrame, k: int = 2) -> DealingRange | None:
    """Most recent confirmed swing high and most recent confirmed swing low.  None if either is missing."""
    sw = P.swings(df, k)
    hi, lo = sw[sw.kind == "high"], sw[sw.kind == "low"]
    if hi.empty or lo.empty:
        return None
    h, l = float(hi.sort_values("pos").iloc[-1].price), float(lo.sort_values("pos").iloc[-1].price)
    return DealingRange(h, l, (h + l) / 2.0)


# ---- components ------------------------------------------------------------------------------
def b1(px: float, dr: DealingRange | None, eq_tol: float) -> int:
    if dr is None:
        return 0
    return 2 if px < dr.eq - eq_tol else (-2 if px > dr.eq + eq_tol else 0)


def b2(d1: pd.DataFrame, max_age: int = 10) -> int:
    """Most recent D1 CISD; stale (older than max_age bars) or none -> 0."""
    c = P.cisd(d1)
    bull = np.flatnonzero(c["bull"].to_numpy())
    bear = np.flatnonzero(c["bear"].to_numpy())
    lb = bull[-1] if len(bull) else -1
    lr = bear[-1] if len(bear) else -1
    last = max(lb, lr)
    if last < 0 or (len(d1) - 1 - last) > max_age or lb == lr:
        return 0
    return 1 if lb > lr else -1


def b3(price: float, tier_a_pools: list[P.Pool], atr_h1: float, asymmetry: float = 0.75) -> int:
    """Nearer-pool signal on UN-BREACHED Tier-A pools (caller filters consumed ones)."""
    if not np.isfinite(atr_h1) or atr_h1 <= 0:
        return 0
    up = [p.price - price for p in tier_a_pools if p.tier == "A" and p.price > price]
    dn = [price - p.price for p in tier_a_pools if p.tier == "A" and p.price < price]
    d_up = min(up) / atr_h1 if up else np.inf
    d_dn = min(dn) / atr_h1 if dn else np.inf
    if np.isinf(d_up) and np.isinf(d_dn):
        return 0
    if d_up < d_dn * asymmetry:
        return 1
    if d_dn < d_up * asymmetry:
        return -1
    return 0


def b5(px: float, dr_h4: DealingRange | None) -> int:
    if dr_h4 is None:
        return 0
    return 1 if px < dr_h4.eq else (-1 if px > dr_h4.eq else 0)


def rolling_rho(pair_close: pd.Series, dxy_close: pd.Series, window: int = 60) -> float:
    """Last rolling Pearson correlation of log-returns (aligned on index)."""
    j = pd.concat([np.log(pair_close).diff(), np.log(dxy_close).diff()], axis=1, join="inner").dropna()
    if len(j) < window:
        return float("nan")
    return float(j.iloc[-window:].corr().iloc[0, 1])


def near_dol(price: float, dol: float, atr_h1: float, frac: float = 0.25) -> bool:
    return abs(price - dol) <= frac * atr_h1


def divergence_signal(pair: str, pair_bars: pd.DataFrame, dxy_bars: pd.DataFrame, location_ok: bool,
                      cfg: EngineConfig | None = None, lookback: int = 20) -> tuple[int, str]:
    """B4.  Returns (signal, status) with status in ok | no_data | gate1_corr | gate2_location | killed_rho_flip.

    Gate 1: |rho60| >= rho_min_smt.  Gate 2: ``location_ok`` (divergent swing inside an H1+ PD array or within
    0.25 ATR(H1) of the DOL; evaluated by the caller).  G1 kill: |rho60| > rho_kill with the correlation sign flipped
    against expectation (negative for USD-quote pairs, positive for USD-base) -> signal killed.
    Interpretation: pair "lower low" = the last bar's low is below the previous ``lookback`` bars' lows (new N-bar
    extreme); DXY "fails higher high" = DXY's last-bar high does NOT exceed its previous N-bar highs.  For USD-base
    pairs the DXY series is mirrored (corroboration reversed), which makes the same rule read correctly under a
    positive correlation (a literal sign inversion of the output would score confirmations as divergences)."""
    cfg = cfg or EngineConfig()
    j = pair_bars[["mid_high", "mid_low", "mid_close"]].add_suffix("_p").join(
        dxy_bars[["mid_high", "mid_low", "mid_close"]].add_suffix("_d"), how="inner").dropna()
    if len(j) < max(61, lookback + 1):
        return 0, "no_data"
    rho = rolling_rho(j["mid_close_p"], j["mid_close_d"], 60)
    if not np.isfinite(rho):
        return 0, "no_data"
    expected_sign = 1 if pair in USD_BASE_PAIRS else -1
    if abs(rho) > cfg.rho_kill and np.sign(rho) != expected_sign:
        return 0, "killed_rho_flip"
    if abs(rho) < cfg.rho_min_smt:
        return 0, "gate1_corr"
    if not location_ok:
        return 0, "gate2_location"
    prev = j.iloc[-lookback - 1:-1]
    last = j.iloc[-1]
    d_hi, d_lo = (last.mid_high_d, last.mid_low_d)
    prev_dhi, prev_dlo = prev.mid_high_d.max(), prev.mid_low_d.min()
    if pair in USD_BASE_PAIRS:                          # mirror DXY
        d_hi, d_lo, prev_dhi, prev_dlo = -d_lo, -d_hi, -prev_dlo, -prev_dhi
    pair_ll = last.mid_low_p < prev.mid_low_p.min()
    pair_hh = last.mid_high_p > prev.mid_high_p.max()
    dxy_hh = d_hi > prev_dhi
    dxy_ll = d_lo < prev_dlo
    if pair_ll and not dxy_hh:
        return 1, "ok"
    if pair_hh and not dxy_ll:
        return -1, "ok"
    return 0, "ok"


def weekly_profile_signal(*_a, **_k) -> int:
    """[C] Wired in, weight pinned to 0 (W_WEEKLY).  Returns 0 until the §18 corpus test defines it."""
    return 0


# ---- composite -------------------------------------------------------------------------------
@dataclass(frozen=True)
class BiasResult:
    bias: str
    B: float
    parts: dict


def _decide(B: float, thr: float) -> str:
    return LONG if B >= thr else SHORT if B <= -thr else FLAT


def compute_bias(*, d1: pd.DataFrame, h4: pd.DataFrame, price: float, tier_a_pools: list[P.Pool], atr_h1: float,
                 b4_signal: int = 0, cfg: EngineConfig | None = None, b5_px: str = "h4") -> BiasResult:
    """d1/h4: CLOSED bars at the 02:00 freeze (use ``closed_bars``).  ``price`` = last price at the freeze (B3).
    Spec conflict RESOLVED by the owner (2026-11-29): B5 uses the H4 close (§6.5 prose is authoritative; the Appendix
    A D1-close line is a copy-paste error).  b5_px='d1' remains available only for reproducing the Appendix."""
    cfg = cfg or EngineConfig()
    atr_d1 = P.atr(d1, cfg.atr_period)
    eq_tol = cfg.req_eq_tol * float(atr_d1.iloc[-1]) if np.isfinite(atr_d1.iloc[-1]) else 0.0
    px = float(d1["mid_close"].iloc[-1])
    dr_d1, dr_h4 = dealing_range(d1, cfg.swing_fractal_k), dealing_range(h4, cfg.swing_fractal_k)
    parts = {
        "B1": b1(px, dr_d1, eq_tol), "B2": b2(d1, cfg.cisd_staleness),
        "B3": b3(price, tier_a_pools, atr_h1, cfg.dol_asymmetry), "B4": b4_signal,
        "B5": b5(px if b5_px == "d1" else float(h4["mid_close"].iloc[-1]), dr_h4), "B6": weekly_profile_signal(),
    }
    B = parts["B1"] + parts["B2"] + parts["B3"] + parts["B4"] + parts["B5"] + W_WEEKLY * parts["B6"]
    return BiasResult(_decide(B, cfg.bias_threshold), float(B), parts)


# ---- dollar bias (§6.8) -----------------------------------------------------------------------
def series_valid(dxy: pd.DataFrame, now: pd.Timestamp, bar_minutes: int, max_stale_bars: int = 2,
                 synthetic_ok: bool = True) -> bool:
    """Fails closed: missing, stale (> max_stale_bars signal bars old), NaN last bar, or failed synthetic check."""
    if dxy is None or dxy.empty or not synthetic_ok or not np.isfinite(dxy["mid_close"].iloc[-1]):
        return False
    age = now - (dxy.index[-1] + pd.Timedelta(minutes=bar_minutes))
    return age <= pd.Timedelta(minutes=bar_minutes * max_stale_bars)


def compute_dollar_bias(*, valid: bool, d1: pd.DataFrame, h4: pd.DataFrame, price: float, tier_a_pools: list[P.Pool],
                        atr_h1: float, cfg: EngineConfig | None = None) -> tuple[str, float]:
    """B_usd = B1 + B2 + B3 + B5 (+ W_WEEKLY*B6) on the DXY series; B4 omitted."""
    cfg = cfg or EngineConfig()
    if not valid:
        return USD_FLAT_INVALID, 0.0
    r = compute_bias(d1=d1, h4=h4, price=price, tier_a_pools=tier_a_pools, atr_h1=atr_h1, b4_signal=0, cfg=cfg)
    b = r.B
    return (USD_UP if b >= cfg.dxy_bias_threshold else USD_DOWN if b <= -cfg.dxy_bias_threshold else USD_FLAT), b


CROSS_PROXY = {"GBPJPY": ("GBPUSD", "USDJPY")}      # crosses scored from their USD legs (no DXY)


def required_dollar_direction(pair: str, bias: str) -> str:
    """USD-quote (EUR/GBP/AUD/NZD/XAU vs USD): pair LONG needs USD down.  USD-base: pair LONG needs USD up."""
    long = bias == LONG
    if pair in USD_BASE_PAIRS:
        return USD_UP if long else USD_DOWN
    return USD_DOWN if long else USD_UP


def dollar_agrees(pair: str, bias: str, dxy_bias: str, mode: str = "strict") -> bool:
    if dxy_bias == USD_FLAT_INVALID or bias == FLAT:
        return False
    if dxy_bias == required_dollar_direction(pair, bias):
        return True
    return dxy_bias == USD_FLAT and mode == "permissive"


def direction_permitted(pair: str, bias: str) -> bool:
    """C5: gold is long-only."""
    return not (pair == "XAUUSD" and bias == SHORT) and bias != FLAT


def decoupled(rho60: float, cfg: EngineConfig | None = None) -> bool:
    """Stage-2 decoupling suspension (App. A.1 / §7.5 as recorded in the config): |rho60| < rho_kill -> stand down.
    Distinct from the B4 sign-flip kill above (the two readings of G1 appear in different places of the spec)."""
    cfg = cfg or EngineConfig()
    return not np.isfinite(rho60) or abs(rho60) < cfg.rho_kill


def g1_cascade_kill(b4_status: str) -> bool:
    """Owner decision 2026-11-29: a flipped-correlation kill (|rho60| > rho_kill with the wrong sign) kills the ENTIRE
    cascade for this instrument this session [G]; the rho_min_smt gate only zeroes B4 [E]."""
    return b4_status == "killed_rho_flip"
