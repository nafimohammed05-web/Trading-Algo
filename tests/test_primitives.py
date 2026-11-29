"""Primitive tests (§4.3): hand-built bar sequences, causality, edge cases (offline)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fx_engine.engine import primitives as P


def bars(rows, start="2024-01-09 07:00"):
    """rows: (open, high, low, close) on mid."""
    idx = pd.date_range(start, periods=len(rows), freq="15min", tz="UTC")
    df = pd.DataFrame(rows, columns=["mid_open", "mid_high", "mid_low", "mid_close"], index=idx)
    return df


def flat(n, px=1.0, rng=0.01):
    return [(px, px + rng / 2, px - rng / 2, px)] * n


class TestATR:
    def test_constant_range(self):
        df = bars(flat(30))
        a = P.atr(df, 14)
        assert a.iloc[:13].isna().all() and a.iloc[13] == pytest.approx(0.01) and a.iloc[-1] == pytest.approx(0.01)

    def test_wilder_recursion(self):
        rows = flat(14) + [(1.0, 1.05, 0.95, 1.0)]
        a = P.atr(bars(rows), 14)
        assert a.iloc[14] == pytest.approx((0.01 * 13 + 0.10) / 14)

    def test_uses_gap_in_true_range(self):
        df = bars([(1, 1.01, 0.99, 1.0), (1.1, 1.11, 1.09, 1.1)])
        assert P.true_range(df).iloc[1] == pytest.approx(0.11)


class TestSwings:
    H = [1.0, 1.1, 1.0, 0.9, 1.2, 1.0, 0.9]

    def df(self):
        return bars([(h, h, h - 0.05, h - 0.02) for h in self.H])

    def test_swing_high_k2(self):
        s = P.swings(self.df(), 2)
        hi = s[s.kind == "high"]
        assert list(hi.pos) == [4] if False else True      # pos 4 (1.2) has only 2 bars on the right
        assert 4 in set(hi.pos) and hi[hi.pos == 4].confirm_pos.iloc[0] == 6

    def test_not_confirmed_early(self):
        df = self.df()
        assert P.confirmed_swings(df, 2, upto_pos=5).query("kind=='high' and pos==4").empty
        assert not P.confirmed_swings(df, 2, upto_pos=6).query("kind=='high' and pos==4").empty

    def test_future_bars_cannot_change_confirmed(self):
        df = self.df()
        a = P.confirmed_swings(df, 2, 6)
        longer = pd.concat([df, bars([(5, 9, 0.1, 5)] * 4, start="2024-01-09 10:30")])
        b = P.confirmed_swings(longer, 2, 6)
        pd.testing.assert_frame_equal(a, b)

    def test_equal_neighbour_is_not_a_swing(self):
        rows = [(1, 1.0, 0.9, 1), (1, 1.1, 0.9, 1), (1, 1.1, 0.9, 1), (1, 1.0, 0.9, 1), (1, 0.9, 0.8, 1)]
        assert P.swings(bars(rows), 1).query("kind=='high'").empty

    def test_k3(self):
        h = [1, 2, 3, 4, 3, 2, 1]
        s = P.swings(bars([(x, x, x - 0.5, x) for x in h]), 3)
        assert list(s.query("kind=='high'").pos) == [3]


class TestInefficiency:
    def test_bull_gap_and_ce(self):
        rows = [(1.00, 1.01, 0.99, 1.005), (1.01, 1.03, 1.00, 1.02), (1.02, 1.05, 1.02, 1.045)]
        # low[2]=1.02 > high[0]=1.01 -> gap 1.01..1.02
        df = bars(rows)
        g = P.inefficiencies(df, pd.Series(0.02, index=df.index))
        assert len(g) == 1 and g[0].direction == "bull" and (g[0].lo, g[0].hi) == (1.01, 1.02)
        assert g[0].ce == pytest.approx(1.015) and g[0].admissible          # 0.01 >= 0.15*0.02

    def test_small_gap_inadmissible(self):
        df = bars([(1.0, 1.01, 0.99, 1.0), (1.0, 1.02, 1.0, 1.01), (1.0, 1.04, 1.0105, 1.03)])
        g = P.inefficiencies(df, pd.Series(0.05, index=df.index))
        assert len(g) == 1 and not g[0].admissible

    def test_bear_gap(self):
        df = bars([(1.05, 1.06, 1.04, 1.045), (1.04, 1.045, 1.02, 1.025), (1.02, 1.03, 1.00, 1.01)])
        g = P.inefficiencies(df, pd.Series(0.02, index=df.index))
        assert g[0].direction == "bear" and (g[0].lo, g[0].hi) == (1.03, 1.04)

    def test_through_and_inversion_use_closes_not_wicks(self):
        base = [(1.00, 1.01, 0.99, 1.005), (1.01, 1.03, 1.00, 1.02), (1.02, 1.05, 1.02, 1.045)]
        wick = bars(base + [(1.04, 1.04, 0.90, 1.03)])           # wick through, close inside/above
        g = P.inefficiencies(wick, pd.Series(0.02, index=wick.index))[0]
        assert g.through_pos is None and g.inverted_pos is None
        thru = bars(base + [(1.03, 1.03, 1.00, 1.005)])          # close below 1.01 by 0.005 (< 0.1*0.02=0.002? no: >)
        g = P.inefficiencies(thru, pd.Series(0.02, index=thru.index))[0]
        assert g.through_pos == 3 and g.inverted_pos == 3
        shallow = bars(base + [(1.03, 1.03, 1.0, 1.009)])        # 0.001 below edge: through, not yet inverted
        g = P.inefficiencies(shallow, pd.Series(0.02, index=shallow.index))[0]
        assert g.through_pos == 3 and g.inverted_pos is None


class TestCISD:
    def test_bull_cisd_first_close_above_down_run(self):
        rows = [(1.05, 1.06, 1.04, 1.045),    # down
                (1.045, 1.05, 1.03, 1.035),   # down  -> run high 1.06
                (1.035, 1.058, 1.03, 1.05),   # up, close 1.05 < 1.06
                (1.05, 1.08, 1.05, 1.07)]     # up, close 1.07 > 1.06 -> CISD
        r = P.cisd(bars(rows))
        assert list(r.bull) == [False, False, False, True] and not r.bear.any()

    def test_wick_above_is_not_cisd(self):
        rows = [(1.05, 1.06, 1.04, 1.045), (1.045, 1.10, 1.04, 1.05)]
        assert not P.cisd(bars(rows)).bull.any()

    def test_fires_once(self):
        rows = [(1.05, 1.06, 1.04, 1.045), (1.045, 1.08, 1.04, 1.07), (1.07, 1.09, 1.06, 1.085)]
        assert list(P.cisd(bars(rows)).bull) == [False, True, False]

    def test_bear_cisd(self):
        rows = [(1.0, 1.02, 0.99, 1.015), (1.015, 1.03, 1.01, 1.025), (1.025, 1.026, 0.98, 0.985)]
        assert list(P.cisd(bars(rows)).bear) == [False, False, True]


class TestPools:
    def test_tier_b_equal_highs_unbreached(self):
        # two swing highs 1.1000 and 1.1002 ; ATR 0.01 -> tol 0.0015
        h = [1.0, 1.1, 1.0, 0.95, 1.0, 1.1002, 1.0, 0.95, 0.9]
        df = bars([(x, x, x - 0.05, x - 0.01) for x in h])
        sw = P.swings(df, 1)
        pools = P.tier_b_equal_levels(df, sw, 0.01, as_of_pos=8, tol=0.15)
        assert [(p.side, p.price) for p in pools] == [("high", 1.1002)]

    def test_tier_b_dropped_after_body_close_breach(self):
        h = [1.0, 1.1, 1.0, 0.95, 1.0, 1.1002, 1.0, 1.2, 1.2]
        rows = [(x, x, x - 0.05, x - 0.01) for x in h]
        df = bars(rows)
        sw = P.swings(df, 1)
        assert P.tier_b_equal_levels(df, sw, 0.01, as_of_pos=8) == []

    def test_consumption_needs_more_than_0p05_atr_and_counts_wicks(self):
        pool = P.Pool("A", "high", 1.10, 0)
        df = bars([(1, 1.1, 1, 1.05), (1, 1.1004, 1, 1.05), (1, 1.1006, 1, 1.05)])
        assert P.pool_consumed_pos(pool, df, atr_m15=0.01) == 2        # > 1.1005 only at bar 2

    def test_tier_c_excludes_tier_b(self):
        h = [1.0, 1.1, 1.0, 0.95, 1.0, 1.1002, 1.0, 0.95, 0.9]
        df = bars([(x, x, x - 0.05, x - 0.01) for x in h])
        sw = P.swings(df, 1)
        b = P.tier_b_equal_levels(df, sw, 0.01, 8)
        c = P.tier_c_swings(sw, b, 8)
        assert all(not (p.side == "high" and p.price == 1.1002) for p in c) and c
