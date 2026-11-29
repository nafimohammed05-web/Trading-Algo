"""Event blackout + calm test (§7.4), offline with synthetic M1 data."""
from __future__ import annotations

import numpy as np
import pandas as pd

from fx_engine.config.params import EngineConfig
from fx_engine.engine import events as E

T = pd.Timestamp("2024-01-09 13:30", tz="UTC")   # 08:30 NY
cfg = EngineConfig()


def m1(start="2024-01-09 10:00", minutes=420, spread=0.0001, rng=0.0002):
    idx = pd.date_range(start, periods=minutes, freq="1min", tz="UTC")
    return pd.DataFrame({"mid_open": 1.0, "mid_high": 1.0 + rng / 2, "mid_low": 1.0 - rng / 2, "mid_close": 1.0,
                         "spread": spread}, index=idx)


def snorm_for(df, val=0.0001):
    from fx_engine.data.timeutil import session_end_date
    sess = pd.DatetimeIndex(sorted(set(session_end_date(df.index))))
    return pd.DataFrame(val, index=sess, columns=range(288))


def test_calm_all_quiet():
    d = m1()
    c = E.calm_mask(d, snorm_for(d), base=0.0002, cfg=cfg)
    assert not c.iloc[:4].any() and c.iloc[4:].all()            # needs 5 bars


def test_calm_fails_on_wide_spread_bar():
    d = m1()
    d.loc[d.index[50], "spread"] = 0.0003                         # 3 x s_norm
    c = E.calm_mask(d, snorm_for(d), base=0.0002, cfg=cfg)
    assert not c.iloc[50:55].any() and c.iloc[55] and c.iloc[49]


def test_calm_range_uses_mean_not_each_bar():
    d = m1()
    d.loc[d.index[60], "mid_high"] = 1.0 + 0.0005                 # one TR=0.0006 bar: mean of 5 = 0.00028 <= 0.0003
    c = E.calm_mask(d, snorm_for(d), base=0.0002, cfg=cfg)
    assert c.iloc[60]
    d.loc[d.index[61], "mid_high"] = 1.0 + 0.0020                 # mean now > 1.5 x base
    c = E.calm_mask(d, snorm_for(d), base=0.0002, cfg=cfg)
    assert not c.iloc[61]


def test_calm_fails_closed_without_snorm():
    d = m1()
    empty = snorm_for(d, np.nan)
    assert not E.calm_mask(d, empty, base=0.0002, cfg=cfg).any()
    assert not E.calm_mask(d, snorm_for(d), base=float("nan"), cfg=cfg).any()


def test_tr_base_median_in_window():
    d = m1()
    assert abs(E.tr_base(d, T) - 0.0002) < 1e-9


def phases(calm_from_min, calm_until_min=None, minutes=300):
    idx = pd.date_range(T - pd.Timedelta(minutes=90), periods=minutes, freq="1min")
    cal = pd.Series(False, index=idx)
    start = T + pd.Timedelta(minutes=calm_from_min)
    end = start + pd.Timedelta(minutes=calm_until_min) if calm_until_min is not None else idx[-1] + pd.Timedelta(minutes=1)
    cal[(idx >= start) & (idx < end)] = True
    return E.event_phases(idx, T, cal, cfg), idx


def at(ph, minutes):
    return ph[T + pd.Timedelta(minutes=minutes)]


def test_phase_sequence_when_calm_quickly():
    ph, _ = phases(calm_from_min=20)
    assert at(ph, -61) == E.NORMAL and at(ph, -60) == E.PRE and at(ph, -1) == E.PRE
    assert at(ph, 0) == E.IMPULSE and at(ph, 14) == E.IMPULSE
    assert at(ph, 15) == E.SETTLING and at(ph, 19) == E.SETTLING
    assert at(ph, 20) == E.REENGAGE and at(ph, 49) == E.REENGAGE
    assert at(ph, 50) == E.NORMAL


def test_calm_during_impulse_does_not_end_it():
    ph, _ = phases(calm_from_min=0)
    assert at(ph, 10) == E.IMPULSE and at(ph, 15) == E.REENGAGE


def test_never_calm_blocks_after_120():
    ph, _ = phases(calm_from_min=10_000)
    assert at(ph, 120) == E.SETTLING and at(ph, 121) == E.BLOCKED and at(ph, 200) == E.BLOCKED


def test_calm_failure_in_reengage_returns_to_settling_and_restarts_window():
    ph, _ = phases(calm_from_min=20, calm_until_min=10)          # calm 20..29 then lost
    assert at(ph, 25) == E.REENGAGE and at(ph, 30) == E.SETTLING


def test_block_ends_with_session():
    idx = pd.date_range(T - pd.Timedelta(minutes=90), periods=2000, freq="1min")
    cal = pd.Series(False, index=idx)
    end = T + pd.Timedelta(hours=4)
    ph = E.event_phases(idx, T, cal, cfg, session_end=end)
    assert ph[end - pd.Timedelta(minutes=1)] == E.BLOCKED and ph[end + pd.Timedelta(hours=1)] == E.NORMAL


def test_combine_takes_most_restrictive():
    ph1, idx = phases(20)
    ph2 = pd.Series(E.NORMAL, index=idx)
    out = E.combine_phases([ph1, ph2], idx)
    assert out[T] == E.IMPULSE


def test_pair_events_and_gold():
    evs = [E.Event(T, "USD", "CPI"), E.Event(T, "EUR", "ECB"), E.Event(T, "JPY", "BoJ")]
    assert [e.currency for e in E.pair_events("EURUSD", evs)] == ["USD", "EUR"] or len(E.pair_events("EURUSD", evs)) == 2
    assert [e.currency for e in E.pair_events("XAUUSD", evs)] == ["USD"]


def test_escalation_two_events_within_90min():
    a = E.Event(T, "USD", "CPI")
    b = E.Event(T + pd.Timedelta(minutes=80), "EUR", "ECB")
    c = E.Event(T + pd.Timedelta(days=3), "USD", "NFP")
    assert len(E.escalation_session_blocked([a, b, c])) == 1
    assert E.escalation_session_blocked([a, E.Event(T + pd.Timedelta(minutes=91), "EUR")]) == set()


def test_validate_events():
    ok = [E.Event(T, "USD", "CPI"), E.Event(T + pd.Timedelta(hours=1), "EUR", "ECB")]
    assert E.validate_events(ok) == []
    bad = [E.Event(T + pd.Timedelta(hours=1), "XXX", "a"), E.Event(T, "USD", "b")]
    assert len(E.validate_events(bad)) == 2


def test_distorted_buckets_cover_window_and_feed_snorm():
    from fx_engine.data.snorm import session_and_bucket
    d = E.distorted_buckets([E.Event(T, "USD", "CPI")])
    s, b = session_and_bucket(pd.DatetimeIndex([T, T - pd.Timedelta(minutes=60), T + pd.Timedelta(minutes=120)]))
    assert all((x, y) in d for x, y in zip(s, b))
    s2, b2 = session_and_bucket(pd.DatetimeIndex([T + pd.Timedelta(minutes=180)]))
    assert (s2[0], b2[0]) not in d
