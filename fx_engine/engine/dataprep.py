"""Build a cascade ``InstrumentData`` from the verified store (data/store) for a date range."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..config.params import EngineConfig
from ..data.resample import resample_bars
from ..data.snorm import lookup
from ..data.store import read_verified
from ..data.timeutil import session_end_date
from . import events as EV
from . import primitives as P
from .cascade import DxyData, InstrumentData, TF_MIN
from .session import SessionClock

TF_S = {"EURUSD": "M5", "GBPUSD": "M5", "GBPJPY": "M5"}   # GBPJPY M5 by owner (trades M5)          # §4.2: M5 for EURUSD/GBPUSD, M15 otherwise
TF_C = {"M5": "M15", "M15": "H1", "H1": "H4"}   # H1 only as a sensitivity override (tf_s=)
QUOTE_VIA_USD = {"USDJPY": ("USDJPY", True), "USDCHF": ("USDCHF", True), "USDCAD": ("USDCAD", True)}


def _bars(store: Path, inst: str, tf: str, lo: pd.Timestamp, hi: pd.Timestamp) -> pd.DataFrame:
    df = read_verified(store / inst / tf / "bars.parquet").dropna(subset=["mid_close"])
    return df[(df.index >= lo) & (df.index <= hi)]


def _known_at(series: pd.Series, bar_min: int, target: pd.DatetimeIndex) -> np.ndarray:
    closed = series.copy()
    closed.index = closed.index + pd.Timedelta(minutes=bar_min)
    return closed.reindex(closed.index.union(target)).ffill().reindex(target).to_numpy()


def gbp_per_quote_fn(store: Path, inst: str, lo, hi):
    """GBP per unit of the pair's quote currency, from H1 mids (USD legs via GBPUSD)."""
    gbpusd = _bars(store, "GBPUSD", "H1", lo, hi)["mid_close"]
    if inst == "GBPJPY":                       # quote currency is JPY: GBP per JPY = 1 / GBPJPY
        ser = 1.0 / _bars(store, inst, "H1", lo, hi)["mid_close"]
    elif inst in QUOTE_VIA_USD:
        usdq = _bars(store, inst, "H1", lo, hi)["mid_close"]
        ser = (1.0 / usdq) * (1.0 / gbpusd.reindex(usdq.index).ffill())
    else:
        ser = 1.0 / gbpusd
    ser = ser.dropna()
    return lambda t: float(ser.asof(t)) if len(ser) else float("nan")


def event_series(m1: pd.DataFrame, snorm_table: pd.DataFrame, evts: list[EV.Event], cfg: EngineConfig):
    """Per-M1 event phase and calm flag, plus the set of escalation-blocked sessions."""
    clock = SessionClock(cfg)
    phase = pd.Series(EV.NORMAL, index=m1.index, dtype=object)
    calm = pd.Series(True, index=m1.index)
    rank = {k: v for k, v in EV._PREC.items()}
    for e in evts:
        T = e.ts_utc
        lo, hi = T - pd.Timedelta(minutes=120), T + pd.Timedelta(minutes=400)
        win = m1[(m1.index >= lo) & (m1.index <= hi)]
        if win.empty:
            continue
        base = EV.tr_base(m1, T, contaminated=any(abs((o.ts_utc - T).total_seconds()) <= 5400 and o is not e for o in evts))
        cm = EV.calm_mask(win, snorm_table, base, cfg)
        sd = pd.Timestamp(session_end_date(pd.DatetimeIndex([T]))[0])
        ph = EV.event_phases(win.index, T, cm, cfg, session_end=clock.instant(sd, cfg.t_rollover))
        cur = phase.loc[win.index]
        better = ph.map(rank) > cur.map(rank)
        phase.loc[win.index[better.to_numpy()]] = ph[better]
        calm.loc[win.index] = calm.loc[win.index] & cm
    return phase, calm, EV.escalation_session_blocked(evts)


def build_instrument_data(store, inst: str, start: str, end: str, events: list[EV.Event] | None = None,
                          cfg: EngineConfig | None = None, tf_s: str | None = None) -> InstrumentData:
    """``tf_s`` overrides the default signal timeframe (sensitivity runs only; the defaults in TF_S are unchanged)."""
    cfg = cfg or EngineConfig()
    store = Path(store)
    t0, t1 = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    tfs = tf_s or TF_S.get(inst, "M15")
    tfc = TF_C[tfs]
    lead = pd.Timedelta(days=21)
    bars = _bars(store, inst, tfs, t0 - lead, t1)
    barc = _bars(store, inst, tfc, t0 - lead, t1)
    h1 = _bars(store, inst, "H1", t0 - pd.Timedelta(days=60), t1)
    h4 = _bars(store, inst, "H4", t0 - pd.Timedelta(days=200), t1)
    d1 = _bars(store, inst, "D1", t0 - pd.Timedelta(days=600), t1)
    m15 = bars if tfs == "M15" else _bars(store, inst, "M15", t0 - lead, t1)
    atr_s = P.atr(bars, cfg.atr_period)
    atr15_at = _known_at(P.atr(m15, cfg.atr_period), 15, bars.index)
    atrh1_at = _known_at(P.atr(_bars(store, inst, "H1", t0 - pd.Timedelta(days=60), t1), cfg.atr_period), 60, bars.index)
    m1 = _bars(store, inst, "M1", t0 - pd.Timedelta(days=3), t1)
    sn_table = read_verified(store / inst / "snorm.parquet")
    m1_snorm = lookup(sn_table, m1.index)
    dxy = None
    dpath = store / "DXY" / "M1" / "bars.parquet"
    if dpath.exists():
        dm1 = read_verified(dpath)
        dm1 = dm1[(dm1.index >= t0 - pd.Timedelta(days=600)) & (dm1.index <= t1)]
        # The stored synthetic DXY holds M1 CLOSES only: open/high/low of a minute are set to its close, so higher
        # timeframe highs/lows are the extremes of minute closes (a slight understatement of true extremes).
        dm1 = dm1.copy()
        for c in ("open", "high", "low"):
            dm1[f"mid_{c}"] = dm1["mid_close"]
        for side in ("bid", "ask"):
            for c in ("open", "high", "low", "close"):
                dm1[f"{side}_{c}"] = dm1[f"mid_{c}"]
        dm1["ticks"], dm1["spread"] = 1, 0.0
        dxy = DxyData(*(resample_bars(dm1, tf) for tf in (tfs, "H1", "H4", "D1")))
    evts = EV.pair_events(inst, events or [])
    phase = calm = None
    blocked: set = set()
    if evts:
        phase, calm, blocked = event_series(m1, sn_table, evts, cfg)
    return InstrumentData(
        inst=inst, tf_s=tfs, bars=bars, barc=barc, h1=h1, h4=h4, d1=d1, atr_s=atr_s, atr15_at=atr15_at, atrh1_at=atrh1_at,
        m1_spread=m1["spread"], m1_snorm=m1_snorm, dxy=dxy, gbp_per_quote=gbp_per_quote_fn(store, inst, t0 - lead, t1),
        event_phase=phase, calm=calm, blocked_sessions=blocked, m1=m1)
