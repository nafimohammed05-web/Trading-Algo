"""Macro event blackout and calm test (§7.4).

Event SOURCE is undecided: ``load_events_csv`` reads a user-supplied file (columns: ts_utc, currency, name).
Everything here is pure functions over M1 frames so it is testable offline.

Interpretations the spec leaves open (marked where used):
  * The T+120 deadline also applies if calm fails during re-engagement and the pair falls back to settling.
  * Pre-event position reduction is an execution concern; this module only reports the phase.
  * Multi-event / two-currency pairs: per-event phase arrays are combined by precedence
    blocked > pre > impulse > settling > reengage > normal.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config.params import EngineConfig
from ..data.snorm import lookup
from ..data.timeutil import to_ny

PRE, IMPULSE, SETTLING, REENGAGE, NORMAL, BLOCKED = "pre", "impulse", "settling", "reengage", "normal", "blocked"
_PREC = {BLOCKED: 5, PRE: 4, IMPULSE: 3, SETTLING: 2, REENGAGE: 1, NORMAL: 0}

PAIR_CCYS = {
    "EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD"), "USDJPY": ("USD", "JPY"), "USDCHF": ("USD", "CHF"),
    "GBPJPY": ("GBP", "JPY"),
    "AUDUSD": ("AUD", "USD"), "USDCAD": ("USD", "CAD"), "NZDUSD": ("NZD", "USD"),
    "XAUUSD": ("USD",),           # §7.4: gold is blacked out on the USD list
}
# Tier-1 event names per currency (informational filter for loaders; matching is by the `currency` column).
TIER1 = {
    "USD": ["CPI", "NFP", "FOMC rate decision", "FOMC minutes", "PCE", "Advance GDP", "ISM Manufacturing"],
    "EUR": ["ECB rate decision", "Flash HICP", "German ZEW", "German Ifo"],
    "GBP": ["BoE rate decision", "BoE minutes", "CPI", "Labour market"],
    "JPY": ["BoJ rate decision", "BoJ outlook report", "MoF intervention"],
    "AUD": ["RBA rate decision"], "NZD": ["RBNZ rate decision"],
    "CAD": ["BoC rate decision", "Employment"],
}


@dataclass(frozen=True)
class Event:
    ts_utc: pd.Timestamp
    currency: str
    name: str = ""


def load_events_csv(path) -> list[Event]:
    df = pd.read_csv(path)
    return [Event(pd.Timestamp(r.ts_utc, tz="UTC") if pd.Timestamp(r.ts_utc).tzinfo is None
                  else pd.Timestamp(r.ts_utc).tz_convert("UTC"), str(r.currency).upper(), str(getattr(r, "name", "")))
            for r in df.itertuples()]


def pair_events(pair: str, events: list[Event], extra: dict[str, list[str]] | None = None) -> list[Event]:
    ccys = set(PAIR_CCYS[pair])
    out = [e for e in events if e.currency in ccys]
    if pair == "USDCAD" and extra:
        out += [e for e in events if e.currency == "CAD" and e.name in extra.get("USDCAD", [])]
    return sorted(set(out), key=lambda e: e.ts_utc)


def escalation_session_blocked(evts: list[Event], window_min: int = 90) -> set:
    """Session dates (NY 17:00 sessions) in which two Tier-1 events for the pair fall within window_min."""
    from ..data.timeutil import session_end_date
    ts = [e.ts_utc for e in sorted(evts, key=lambda e: e.ts_utc)]
    out = set()
    for a, b in zip(ts, ts[1:]):
        if (b - a) <= pd.Timedelta(minutes=window_min):
            idx = pd.DatetimeIndex([a, b])
            out.update(session_end_date(idx))
    return out


# ---- calm test ------------------------------------------------------------------------------
def tr_base(m1: pd.DataFrame, T: pd.Timestamp, contaminated: bool = False, sessions: int = 20) -> float:
    """Median M1 true range over [T-90, T-60).  Falls back to the median over the same NY time-of-day window on the
    trailing ``sessions`` weekdays when ``contaminated`` (the caller determines contamination from the calendar)."""
    from .primitives import true_range
    tr = true_range(m1)
    a, b = T - pd.Timedelta(minutes=90), T - pd.Timedelta(minutes=60)
    if not contaminated:
        seg = tr[(tr.index >= a) & (tr.index < b)]
        if len(seg) >= 10:
            return float(seg.median())
    vals = []
    ny_a = to_ny(pd.DatetimeIndex([a]))[0]
    d, got = 1, 0
    while got < sessions and d < 60:
        day = ny_a - pd.Timedelta(days=d)
        d += 1
        if day.dayofweek >= 5:
            continue
        s = day.tz_convert("UTC")
        seg = tr[(tr.index >= s) & (tr.index < s + pd.Timedelta(minutes=30))]
        if len(seg):
            vals.append(seg.to_numpy())
            got += 1
    return float(np.median(np.concatenate(vals))) if vals else float("nan")


def calm_mask(m1: pd.DataFrame, snorm_table: pd.DataFrame, base: float, cfg: EngineConfig | None = None) -> pd.Series:
    """Calm(t): for each of the last calm_bars M1 bars (a) spread <= mult x s_norm, and (b) the mean M1 true range
    over those bars <= range_mult x TR_base.  NaN anywhere in the window -> not calm (fail closed)."""
    from .primitives import true_range
    cfg = cfg or EngineConfig()
    n = cfg.calm_bars
    sn = lookup(snorm_table, m1.index)
    ok_a = ((m1["spread"] <= cfg.calm_spread_mult * sn) & sn.notna()).astype(float)
    a_all = ok_a.rolling(n).min() == 1.0
    tr_mean = true_range(m1).rolling(n).mean()
    b = (tr_mean <= cfg.calm_range_mult * base) if np.isfinite(base) else pd.Series(False, index=m1.index)
    return (a_all & b).fillna(False).rename("calm")


# ---- phases ---------------------------------------------------------------------------------
def event_phases(index: pd.DatetimeIndex, T: pd.Timestamp, calm: pd.Series, cfg: EngineConfig | None = None,
                 session_end: pd.Timestamp | None = None) -> pd.Series:
    """Phase for one event at every M1 timestamp in ``index`` (bar start times; a bar's phase is decided with its
    own close, so calm is read at that bar).  ``session_end`` bounds 'blocked for the remainder of the session'."""
    cfg = cfg or EngineConfig()
    ph = pd.Series(NORMAL, index=index, dtype=object)
    m = lambda x: T + pd.Timedelta(minutes=x)  # noqa: E731
    ph[(index >= m(-60)) & (index < T)] = PRE
    ph[(index >= T) & (index < m(15))] = IMPULSE
    cal = calm.reindex(index).fillna(False).to_numpy()
    deadline = m(120)
    state, first_calm = SETTLING, None
    for i, t in enumerate(index):
        if t < m(15):
            continue
        if session_end is not None and t >= session_end:
            continue            # block (and any stand-down) ends with the session; later bars stay NORMAL here
        if state == BLOCKED:
            ph.iloc[i] = BLOCKED
            continue
        if state == SETTLING:
            if cal[i]:
                state, first_calm = REENGAGE, t
            elif t > deadline:
                state = BLOCKED
                ph.iloc[i] = BLOCKED
                continue
            else:
                ph.iloc[i] = SETTLING
                continue
        if state == REENGAGE:
            if not cal[i]:
                # fall back to settling (deadline still applies)
                state = SETTLING
                if t > deadline:
                    state = BLOCKED
                    ph.iloc[i] = BLOCKED
                else:
                    ph.iloc[i] = SETTLING
                continue
            if t < first_calm + pd.Timedelta(minutes=30):
                ph.iloc[i] = REENGAGE
                continue
            state = NORMAL
        if state == NORMAL:
            ph.iloc[i] = NORMAL
    return ph


def combine_phases(phases: list[pd.Series], index: pd.DatetimeIndex) -> pd.Series:
    if not phases:
        return pd.Series(NORMAL, index=index, dtype=object)
    rank = np.max([p.reindex(index).fillna(NORMAL).map(_PREC).to_numpy() for p in phases], axis=0)
    inv = {v: k for k, v in _PREC.items()}
    return pd.Series([inv[r] for r in rank], index=index, dtype=object, name="event_phase")


SIZE_MULT = {NORMAL: 1.0, REENGAGE: 0.5}


# ---- calendar hygiene + s_norm masking --------------------------------------------------------
def validate_events(events: list[Event]) -> list[str]:
    """Problems with a hand-maintained calendar (empty list = fine)."""
    probs = []
    for e in events:
        if e.currency not in TIER1:
            probs.append(f"{e.ts_utc}: unknown currency {e.currency!r}")
        if e.ts_utc.tzinfo is None:
            probs.append(f"{e.ts_utc}: naive timestamp")
    ts = [e.ts_utc for e in events]
    if ts != sorted(ts):
        probs.append("events not sorted by ts_utc")
    if len(set((e.ts_utc, e.currency, e.name) for e in events)) != len(events):
        probs.append("duplicate events")
    return probs


def distorted_buckets(events: list[Event], before_min: int = 60, after_min: int = 120) -> set:
    """(session_date, 5-min bucket) pairs touched by [T-before, T+after] of any event, for compute_snorm(distorted=...)
    so those buckets take the neighbour fallback (§4.4)."""
    from ..data.snorm import session_and_bucket
    out = set()
    for e in events:
        idx = pd.date_range(e.ts_utc - pd.Timedelta(minutes=before_min), e.ts_utc + pd.Timedelta(minutes=after_min),
                            freq="5min", tz="UTC")
        s, b = session_and_bucket(idx)
        out.update(zip(s, b))
    return out
