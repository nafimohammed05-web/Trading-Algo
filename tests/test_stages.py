"""Stage 3-5 building blocks (§8-§10) on a hand-built bearish setup (offline)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fx_engine.config.params import EngineConfig
from fx_engine.engine import primitives as P
from fx_engine.engine import stages as S

ROWS = [
    (1.0980, 1.0990, 1.0975, 1.0985), (1.0985, 1.0992, 1.0980, 1.0988), (1.0988, 1.0994, 1.0970, 1.0975),
    (1.0975, 1.0990, 1.0965, 1.0985), (1.0985, 1.0995, 1.0975, 1.0990), (1.0990, 1.0996, 1.0980, 1.0992),
    (1.0992, 1.1006, 1.0990, 1.1004),   # 6 excursion, closes beyond L
    (1.1004, 1.1008, 1.0985, 1.0990),   # 7 closes back inside -> sweep, extreme 1.1008
    (1.0990, 1.0992, 1.0970, 1.0975),   # 8
    (1.0975, 1.0976, 1.0950, 1.0955),   # 9 BOS (close < swing low 1.0965) + bear gap 1.0976..1.0985
    (1.0955, 1.0958, 1.0935, 1.0940),   # 10
]
POOL = P.Pool("A", "high", 1.1000, 0, "prev_day")
CFG = EngineConfig()


def mk(rows=ROWS):
    idx = pd.date_range("2024-01-09 12:00", periods=len(rows), freq="5min", tz="UTC")
    df = pd.DataFrame(rows, columns=["mid_open", "mid_high", "mid_low", "mid_close"], index=idx)
    return df, pd.Series(0.002, index=idx)


class TestSweep:
    def test_qualifies(self):
        df, a = mk()
        sw = S.detect_sweeps(df, a, [POOL], "short", 7, 0.004)
        assert len(sw) == 1
        s = sw[0]
        assert (s.start_pos, s.pos, s.extreme_pos, s.tier, s.direction) == (6, 7, 7, "A", "short")
        assert s.extreme == 1.1008 and s.excursion == pytest.approx(0.0008) and s.expiry_pos == 19

    def test_no_sweep_before_close_back(self):
        df, a = mk()
        assert S.detect_sweeps(df, a, [POOL], "short", 6, 0.004) == []

    def test_wrong_bias_or_window(self):
        df, a = mk()
        assert S.detect_sweeps(df, a, [POOL], "long", 7, 0.004) == []
        assert S.detect_sweeps(df, a, [POOL], "short", 7, 0.004, window_ok=False) == []

    def test_excursion_too_large_is_breakout(self):
        rows = list(ROWS)
        rows[7] = (1.1004, 1.1030, 1.0985, 1.0990)               # excursion 0.0030 > 0.75*0.002
        df, a = mk(rows)
        assert S.detect_sweeps(df, a, [POOL], "short", 7, 0.004) == []

    def test_excursion_too_small(self):
        rows = list(ROWS)
        rows[6] = (1.0992, 1.10005, 1.0990, 1.0996)               # 0.00005 < 0.05*0.002
        rows[7] = (1.0996, 1.10005, 1.0985, 1.0990)
        df, a = mk(rows)
        assert S.detect_sweeps(df, a, [POOL], "short", 7, 0.004) == []

    def test_close_back_too_late(self):
        rows = list(ROWS[:6]) + [(1.0992, 1.1006, 1.0990, 1.1004)] * 4 + [(1.1004, 1.1008, 1.0985, 1.0990)]
        df, a = mk(rows)
        assert S.detect_sweeps(df, a, [POOL], "short", 10, 0.004) == []      # 4 bars of excursion

    def test_already_consumed_pool_not_swept(self):
        rows = list(ROWS[:3]) + [(1.0988, 1.1020, 1.0990, 1.0995)] + list(ROWS[3:])   # trades 0.002 above L earlier
        df, a = mk(rows)
        assert S.detect_sweeps(df, a, [POOL], "short", 8, 0.004) == []

    def test_highest_tier_governs_and_rotation(self):
        df, a = mk()
        pb = P.Pool("B", "high", 1.0999, 0, "equal")
        sws = S.detect_sweeps(df, a, [pb, POOL], "short", 7, 0.004)
        assert S.resolve_sweeps(sws).tier == "A"
        long_sw = S.Sweep(pb, "long", 8, 9, 1.0, 9, 0.001, "B", 21)
        assert S.is_rotational(sws[0], long_sw) and not S.is_rotational(sws[0], sws[0])


class TestDisplacement:
    def setup_method(self):
        self.df, self.a = mk()
        self.sw = S.detect_sweeps(self.df, self.a, [POOL], "short", 7, 0.004)[0]

    def test_detects_bos_leg(self):
        d = S.detect_displacement(self.df, self.a, self.sw)
        assert d is not None and (d.a, d.b, d.detect_pos, d.d1) == (7, 9, 9, "bos")
        assert d.sweep_extreme == 1.1008 and d.terminal_extreme == 1.0950 and len(d.gaps) == 1

    def test_wick_through_swing_is_not_bos(self):
        rows = list(ROWS)
        rows[9] = (1.0975, 1.0976, 1.0950, 1.0970)               # wick below 1.0965, close above it
        rows[10] = (1.0970, 1.0971, 1.0966, 1.0968)
        df, a = mk(rows)
        assert S.detect_displacement(df, a, self.sw) is None

    def test_needs_inefficiency(self):
        rows = list(ROWS)
        rows[9] = (1.0975, 1.0990, 1.0950, 1.0955)               # overlaps bar 7: no gap
        rows[10] = (1.0955, 1.0990, 1.0935, 1.0940)
        df, a = mk(rows)
        assert S.detect_displacement(df, a, self.sw) is None

    def test_magnitude_requires_1p5_atr(self):
        df, a = mk()
        d = S.detect_displacement(df, pd.Series(0.01, index=df.index), self.sw)   # leg 0.0058 < 0.015
        assert d is None

    def test_expires_after_n_conf(self):
        cfg = EngineConfig(n_conf=1)
        sw = S.detect_sweeps(self.df, self.a, [POOL], "short", 7, 0.004, cfg)[0]
        assert S.detect_displacement(self.df, self.a, sw, cfg) is None

    def test_efficiency(self):
        assert S.efficiency(self.df, 7, 9) == pytest.approx(0.0035 / 0.0071)

    @pytest.mark.parametrize("e,k,p,dxy,env", [
        (0.6, 0, 1, 1, "LRLR"), (0.6, 1, 1, 0, "NEUTRAL"), (0.6, 2, 1, 1, "HRLR"),
        (0.2, 0, 0, 1, "HRLR"), (0.6, 0, 0, -1, "HRLR"), (0.4, 0, 0, 1, "NEUTRAL"),
    ])
    def test_environment(self, e, k, p, dxy, env):
        assert S.classify_environment(e, k, p, dxy) == env


class TestEntry:
    def setup_method(self):
        self.df, self.a = mk()
        sw = S.detect_sweeps(self.df, self.a, [POOL], "short", 7, 0.004)[0]
        self.dsp = S.detect_displacement(self.df, self.a, sw)
        self.sw = sw

    def test_e1_ce_and_stop_beyond_sweep_extreme(self):
        arr = S.candidate_arrays(self.df, self.a, self.dsp, self.sw)
        e1 = arr[0]
        assert e1.rank == "E1" and e1.entry == pytest.approx(1.09805)
        # far edge 1.0985 is nearer to entry than the sweep extreme 1.1008 -> stop beyond sweep extreme + buffer
        assert e1.stop == pytest.approx(1.1008 + 0.1 * 0.002)

    def test_g7_premium_discount(self):
        assert S.eq_d(self.dsp) == pytest.approx(1.0979)
        assert S.g7_ok("short", 1.09805, self.dsp) and not S.g7_ok("short", 1.0970, self.dsp)
        assert S.g7_ok("long", 1.0970, self.dsp) and not S.g7_ok("long", 1.0990, self.dsp)

    def test_select_ok_and_stop_cap(self):
        arr = S.candidate_arrays(self.df, self.a, self.dsp, self.sw)
        ar, why, _ = S.select_entry(arr, self.dsp, atr_h1=0.004)
        assert ar.rank == "E1" and why == "ok"
        ar, why, _ = S.select_entry(arr, self.dsp, atr_h1=0.002)       # |entry-stop|=0.00295 > 0.002
        assert ar is None and why == "stop_too_wide"

    def test_wrong_half_array_skipped_for_lower_rank(self):
        e1 = S.EntryArray("E1", 1.0970, 1.1010, 1.0985)               # discount for a short -> chasing
        e2 = S.EntryArray("E2", 1.0985, 1.1010, 1.0990)
        ar, why, skipped = S.select_entry([e1, e2], self.dsp, atr_h1=0.01)
        assert ar.rank == "E2" and skipped == [("E1", "g7_chasing")]
        ar, why, _ = S.select_entry([e1], self.dsp, atr_h1=0.01)
        assert ar is None and why == "no_admissible_array"

    def test_order_prices_spread_inside(self):
        e, s = S.order_prices("long", 1.1000, 1.0990, 0.0002)
        assert (e, s) == (pytest.approx(1.1001), pytest.approx(1.0989))
        e, s = S.order_prices("short", 1.1000, 1.1010, 0.0002)
        assert (e, s) == (pytest.approx(1.0999), pytest.approx(1.1011))


class TestCostGate:
    def test_pass_and_fail(self):
        assert S.cost_gate(0.0001, 1.1000, 1.0990, 0.0001)                       # 0.0001/0.001 = 0.10 -> pass (<=)
        assert not S.cost_gate(0.00011, 1.1000, 1.0990, 0.0001)                  # c > 0.10
        assert not S.cost_gate(0.00016, 1.1000, 1.0900, 0.0001)                  # spread > 1.5 x s_norm
        assert not S.cost_gate(0.0001, 1.1000, 1.0990, float("nan"))
        assert S.cost_gate(0.0001, 1.1000, 1.0990, 0.0001, k_c=0.0, f_conv=0.0)
        assert not S.cost_gate(0.0001, 1.1000, 1.0990, 0.0001, f_conv=0.00001)

    def test_lockout(self):
        assert S.spread_lockout(0.0004, 0.0001) and not S.spread_lockout(0.0003, 0.0001)


class TestSessionPools:
    def make(self):
        ny = pd.date_range("2024-01-08 18:00", "2024-01-09 07:00", freq="15min", tz="America/New_York", inclusive="left")
        idx = ny.tz_convert("UTC")
        n = len(idx)
        px = 1.10 + 0.0001 * np.arange(n)
        return pd.DataFrame({"mid_open": px, "mid_high": px + 0.0002, "mid_low": px - 0.0002, "mid_close": px}, index=idx)

    def test_london_and_asian_extremes(self):
        df = self.make()
        pos = int(np.flatnonzero(df.index.tz_convert("America/New_York") == pd.Timestamp("2024-01-09 06:00", tz="America/New_York"))[0])
        pools = {(p.label, p.side): p for p in P.session_pools(df, pos)}
        ny = df.index.tz_convert("America/New_York")
        lon = df[(ny >= pd.Timestamp("2024-01-09 02:00", tz="America/New_York")) & (ny < pd.Timestamp("2024-01-09 05:00", tz="America/New_York"))]
        assert pools[("london", "high")].price == pytest.approx(lon.mid_high.max())
        asi = df[(ny >= pd.Timestamp("2024-01-08 19:00", tz="America/New_York")) & (ny < pd.Timestamp("2024-01-09 02:00", tz="America/New_York"))]
        assert pools[("asian", "low")].price == pytest.approx(asi.mid_low.min())

    def test_london_not_available_until_window_closed(self):
        df = self.make()
        ny = df.index.tz_convert("America/New_York")
        pos = int(np.flatnonzero(ny == pd.Timestamp("2024-01-09 04:30", tz="America/New_York"))[0])   # window still open
        labels = {p.label for p in P.session_pools(df, pos)}
        assert "london" not in labels and "asian" in labels
        pos = int(np.flatnonzero(ny == pd.Timestamp("2024-01-09 04:45", tz="America/New_York"))[0])  # last bar just closed
        assert "london" in {p.label for p in P.session_pools(df, pos)}


def test_displacement_dies_if_price_trades_beyond_sweep_extreme_first():
    rows = list(ROWS)
    rows[8] = (1.0990, 1.1010, 1.0970, 1.0975)       # wick above the sweep extreme 1.1008 before the leg completes
    df, a = mk(rows)
    sw = S.detect_sweeps(df, a, [POOL], "short", 7, 0.004)[0]
    assert S.detect_displacement(df, a, sw) is None
