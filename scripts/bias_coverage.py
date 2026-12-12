"""Diagnostic (counts only, no P&L): per-session bias freeze records + wiring/coverage facts.

Runs ONLY the 02:00 freeze for every session (no setup/sweep/order logic), so it is cheap.
Usage: python scripts/bias_coverage.py INST START END OUT.json
Records per session: date, bias dir, B, B1..B6, b4 status, dollar bias (+B_usd), stage1_ok, dol present, dxy_valid.
"""
from __future__ import annotations
import json
import sys
import warnings

warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd

from fx_engine.config.params import EngineConfig
from fx_engine.data.timeutil import session_end_date
from fx_engine.engine import bias as BI, events as EV
from fx_engine.engine.cascade import Cascade
from fx_engine.engine.dataprep import build_instrument_data


def main(inst, start, end, out):
    ev = EV.load_events_csv("data/events/tier1_events.csv")
    d = build_instrument_data("data/store", inst, start, end, events=ev)
    legs = {leg: Cascade(build_instrument_data("data/store", leg, start, end, events=ev))
            for leg in BI.CROSS_PROXY.get(inst, ())}
    c = Cascade(d, cfg=EngineConfig(), proxy_legs=legs)
    idx = c.idx
    t_close = idx + pd.Timedelta(minutes=c.bar_min)
    sds = pd.DatetimeIndex(session_end_date(t_close - pd.Timedelta(minutes=1)))
    lo = int(idx.searchsorted(pd.Timestamp(start, tz="UTC")))
    hi = int(idx.searchsorted(pd.Timestamp(end, tz="UTC")))
    rows, last = [], None
    for i in range(max(lo, 1), hi):
        sd = pd.Timestamp(sds[i])
        if last is None or sd != last:
            c._new_session(sd, t_close[i])
            last = sd
        s = c.sess
        if s.froze or t_close[i] < c.clock.bias_freeze_instant(sd):
            continue
        c._freeze(i, t_close[i])
        b = s.bias
        dx = d.dxy.s if d.dxy is not None else None
        rows.append(dict(date=str(sd.date()), inst=inst, bias=None if b is None else b.bias,
                         B=None if b is None else b.B, parts=None if b is None else {k: float(v) for k, v in b.parts.items()},
                         b4=list(map(str, s.b4)) if s.b4 else None, dxy_bias=str(s.dxy_bias), dxy_B=float(s.dxy_B or 0.0),
                         stage1_ok=bool(s.stage1_ok), has_dol=s.dol is not None))
    cov = dict(
        dxy_first=str(d.dxy.s.index[0]) if d.dxy is not None else None,
        dxy_last=str(d.dxy.s.index[-1]) if d.dxy is not None else None,
        dxy_synthetic_ok=bool(d.dxy.synthetic_ok) if d.dxy is not None else None,
        bars_first=str(idx[0]), bars_last=str(idx[-1]))
    json.dump(dict(inst=inst, tf=d.tf_s, start=start, end=end, rows=rows, coverage=cov), open(out, "w"))
    print("done", inst, len(rows), "sessions")


if __name__ == "__main__":
    main(*sys.argv[1:5])
