"""Null-model benchmark: random entries at admissible times, same fills, same exit rules.

What a strategy with NO edge looks like under this engine's own cost model: random bar closes inside approved windows, random
direction (gold long only), market entry on the next M1 open (long at ask, short at bid), stop ``stop_atr_mult`` x ATR(TF_s), single
target at ``rr`` x R (default = the G8 minimum), flat at 16:55 NY, fills and slippage from the same ``Position`` simulator as the
strategy.  Deterministic for a given seed.  Plumbing only until the owner signs the arm amendment."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd

from ..config.params import EngineConfig
from ..engine import bias as BI
from ..engine.execution import Position
from ..engine.session import SessionClock

LIQ_H, LIQ_M = 16, 55


def _order(inst, direction, entry_lit, stop_lit, tp, qty=1.0):
    lad = SimpleNamespace(pct1=1.0, tp1=tp, pct2=0.0, tp2=None, runner=None, pct_r=0.0)
    return SimpleNamespace(inst=inst, direction=direction, entry=entry_lit, entry_lit=entry_lit, stop=stop_lit, stop_lit=stop_lit,
                           ladder=lad, qty=qty, score=0, tier="NULL", env="NULL", array_rank="NULL")


def run_null_model(bars: pd.DataFrame, atr_s: pd.Series, m1: pd.DataFrame, inst: str, *, n: int, seed: int = 0,
                   rr: float | None = None, stop_atr_mult: float = 1.0, cfg: EngineConfig | None = None,
                   start=None, end=None, max_tries: int = 100_000) -> list:
    """Return ``n`` closed TradeRecords (fewer if the window is too short)."""
    cfg = cfg or EngineConfig()
    rr = cfg.min_rr if rr is None else rr
    rng = np.random.default_rng(seed)
    clock = SessionClock(cfg)
    bar_min = int(pd.Timedelta(bars.index[1] - bars.index[0]).total_seconds() // 60)
    lo = 0 if start is None else int(bars.index.searchsorted(pd.Timestamp(start, tz="UTC") if pd.Timestamp(start).tzinfo is None else pd.Timestamp(start)))
    hi = len(bars) - 2 if end is None else int(bars.index.searchsorted(pd.Timestamp(end, tz="UTC") if pd.Timestamp(end).tzinfo is None else pd.Timestamp(end)))
    out, tries = [], 0
    a = atr_s.to_numpy()
    while len(out) < n and tries < max_tries and hi > lo:
        tries += 1
        i = int(rng.integers(lo, hi))
        t_close = bars.index[i] + pd.Timedelta(minutes=bar_min)
        t_last = t_close - pd.Timedelta(minutes=1)
        st = clock.state(t_last)
        if st.phase != "active" or not st.g3_admissible or not np.isfinite(a[i]) or a[i] <= 0:
            continue
        direction = "long" if rng.random() < 0.5 else "short"
        if not BI.direction_permitted(inst, BI.LONG if direction == "long" else BI.SHORT):
            direction = "long"
        if t_close not in m1.index:
            continue
        row0 = m1.loc[t_close]
        px = float(row0["ask_open"] if direction == "long" else row0["bid_open"])
        dist = stop_atr_mult * float(a[i])
        sign = 1 if direction == "long" else -1
        stop = px - sign * dist
        tp = px + sign * rr * dist
        o = _order(inst, direction, px, stop, tp)
        spread = float(row0["ask_open"] - row0["bid_open"])
        pos = Position(o, t_close, px, spread, float(a[i]), cfg, rng, 1.0)
        day_end = t_close.tz_convert("America/New_York").normalize() + pd.Timedelta(hours=LIQ_H, minutes=LIQ_M)
        day_end = day_end.tz_convert("UTC") if day_end.tzinfo else day_end
        if t_close >= day_end:
            continue
        j0 = int(m1.index.searchsorted(t_close))
        first = True
        for k in range(j0, len(m1)):
            t = m1.index[k]
            if pos.closed:
                break
            pos.on_m1(t, m1.iloc[k], liquidate=(t >= day_end), same_bar_as_fill=first)
            first = False
        if pos.closed:
            out.append(pos.rec)
    return out
