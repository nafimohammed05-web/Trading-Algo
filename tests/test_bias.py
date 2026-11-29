"""Bias engine tests (§6) on hand-built frames (offline)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fx_engine.config.params import EngineConfig
from fx_engine.engine import bias as B
from fx_engine.engine import primitives as P


def frame(rows, start="2024-01-01 22:00", freq="1D"):
    idx = pd.date_range(start, periods=len(rows), freq=freq, tz="UTC")
    return pd.DataFrame(rows, columns=["mid_open", "mid_high", "mid_low", "mid_close"], index=idx)


def zigzag():
    # swing high at pos 2 (1.20), swing low at pos 5 (1.00) -> EQ 1.10 ; confirmed with k=2
    hl = [(1.10, 1.12, 1.08), (1.12, 1.15, 1.10), (1.15, 1.20, 1.13), (1.13, 1.16, 1.10), (1.10, 1.12, 1.05),
          (1.05, 1.07, 1.00), (1.07, 1.10, 1.04), (1.10, 1.13, 1.08), (1.12, 1.15, 1.10)]
    return frame([(o, h, l, (h + l) / 2) for o, h, l in hl])


class TestDealingRange:
    def test_most_recent_opposite_swings(self):
        dr = B.dealing_range(zigzag(), 2)
        assert (dr.high, dr.low, dr.eq) == (1.20, 1.00, pytest.approx(1.10))

    def test_missing_swing_returns_none(self):
        assert B.dealing_range(frame([(1, 1.1, 0.9, 1)] * 5), 2) is None


class TestComponents:
    def test_b1_discount_premium_equilibrium(self):
        dr = B.DealingRange(1.20, 1.00, 1.10)
        assert B.b1(1.05, dr, 0.02) == 2 and B.b1(1.15, dr, 0.02) == -2 and B.b1(1.11, dr, 0.02) == 0
        assert B.b1(1.12, dr, 0.02) == 0 and B.b1(1.1201, dr, 0.02) == -2
        assert B.b1(1.0, None, 0.02) == 0

    def test_b5_exact_midpoint(self):
        dr = B.DealingRange(1.20, 1.00, 1.10)
        assert B.b5(1.09, dr) == 1 and B.b5(1.11, dr) == -1 and B.b5(1.10, dr) == 0

    def test_b2_recent_and_stale(self):
        rows = [(1.05, 1.06, 1.04, 1.045), (1.045, 1.05, 1.03, 1.035), (1.035, 1.08, 1.03, 1.07)]  # bull CISD at 2
        d = frame(rows + [(1.07, 1.075, 1.065, 1.07)] * 3)
        assert B.b2(d, 10) == 1
        assert B.b2(d, 1) == 0                                 # CISD 3 bars old > 1
        assert B.b2(frame([(1, 1.01, 0.99, 1.0)] * 5), 10) == 0

    def test_b3_nearer_pool(self):
        up = P.Pool("A", "high", 1.1010, 0)
        dn = P.Pool("A", "low", 1.0900, 0)
        assert B.b3(1.1000, [up, dn], 0.01, 0.75) == 1          # 0.1 ATR vs 1.0 ATR
        assert B.b3(1.0910, [up, dn], 0.01, 0.75) == -1
        assert B.b3(1.0955, [up, dn], 0.01, 0.75) == 0          # ~equidistant
        assert B.b3(1.1000, [P.Pool("C", "high", 1.1001, 0)], 0.01) == 0   # only Tier A counts
        assert B.b3(1.1000, [up], 0.01) == 1                     # no pool below -> infinite distance

    def test_weekly_is_zero_weighted(self):
        assert B.W_WEEKLY == 0.0 and B.weekly_profile_signal() == 0


class TestComposite:
    def mk(self, pools=(), price=1.05):
        d1 = zigzag()
        # last D1 close well below EQ (discount) -> B1 +2, B5 uses h4 EQ
        return dict(d1=d1, h4=zigzag(), price=price, tier_a_pools=list(pools), atr_h1=0.01)

    def test_threshold_and_decision(self):
        r = B.compute_bias(**self.mk(), b4_signal=0)
        # D1 close = (1.15+1.10)/2 = 1.125 > EQ 1.10 + tol -> B1 -2 ; B5 -1
        assert r.parts["B1"] == -2 and r.parts["B5"] == -1
        assert r.B == sum(r.parts[k] for k in ("B1", "B2", "B3", "B4", "B5")) and r.bias == (B.SHORT if r.B <= -3 else B.FLAT)

    def test_flat_when_inside_threshold(self):
        r = B.compute_bias(**self.mk(), b4_signal=2)
        assert r.bias == B.FLAT and r.B == r.parts["B1"] + r.parts["B2"] + r.parts["B3"] + 2 + r.parts["B5"]

    def test_closed_bars_excludes_forming_bar(self):
        d1 = zigzag()
        t = pd.Timestamp("2024-01-05 07:00", tz="UTC")           # 02:00 NY on 2024-01-05
        kept = B.closed_bars(d1, "D1", t)
        assert kept.index.max() < pd.Timestamp("2024-01-04 22:00", tz="UTC") + pd.Timedelta(days=1)
        assert len(kept) < len(d1)


def m5(n, drift_p, drift_d, seed=1, start="2024-01-09 07:00"):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n, freq="5min", tz="UTC")
    z = rng.normal(0, 1, n)
    p = 1.10 + np.cumsum(drift_p * z) * 0.0002
    d = 100 + np.cumsum(drift_d * z) * 0.02          # same shocks -> corr sign set by drift signs

    def f(x, w):
        return pd.DataFrame({"mid_open": x, "mid_high": x + w, "mid_low": x - w, "mid_close": x}, index=idx)
    return f(p, 0.0001), f(d, 0.01)


class TestDivergence:
    def test_gate1_low_correlation(self):
        p, _ = m5(120, 1, 1)
        _, d = m5(120, 1, 1, seed=99)
        assert B.divergence_signal("EURUSD", p, d, True)[1] in ("gate1_corr", "killed_rho_flip")

    def test_no_data(self):
        p, d = m5(30, 1, -1)
        assert B.divergence_signal("EURUSD", p, d, True) == (0, "no_data")

    def test_usd_quote_negative_corr_ok_and_location_gate(self):
        p, d = m5(150, 1, -1)
        _, st = B.divergence_signal("EURUSD", p, d, False)
        assert st == "gate2_location"

    def test_bullish_divergence_pair_lower_low_dxy_no_higher_high(self):
        p, d = m5(150, 1, -1)
        p = p.copy(); d = d.copy()
        p.iloc[-1, p.columns.get_loc("mid_low")] = p["mid_low"].iloc[-21:-1].min() - 0.0005    # new N-bar low
        d.iloc[-1, d.columns.get_loc("mid_high")] = d["mid_high"].iloc[-21:-1].max() - 0.001  # DXY fails new high
        sig, st = B.divergence_signal("EURUSD", p, d, True)
        assert (sig, st) == (1, "ok")
        d.iloc[-1, d.columns.get_loc("mid_high")] = d["mid_high"].iloc[-21:-1].max() + 0.5    # both confirm
        assert B.divergence_signal("EURUSD", p, d, True) == (0, "ok")

    def test_sign_flip_kills_signal(self):
        p, d = m5(150, 1, 1)                                   # positive corr for a USD-quote pair (expect negative)
        assert B.divergence_signal("EURUSD", p, d, True) == (0, "killed_rho_flip")

    def test_decoupled(self):
        assert B.decoupled(0.2) and not B.decoupled(-0.5) and B.decoupled(float("nan"))


class TestDollar:
    def test_series_valid_fails_closed(self):
        d = frame([(100, 100.1, 99.9, 100)] * 3, freq="5min", start="2024-01-09 07:00")
        now = pd.Timestamp("2024-01-09 07:20", tz="UTC")
        assert B.series_valid(d, now, 5)                                  # last bar closes 07:15, 5 min old
        assert not B.series_valid(d, now + pd.Timedelta(minutes=20), 5)    # stale
        assert not B.series_valid(d.iloc[:0], now, 5) and not B.series_valid(d, now, 5, synthetic_ok=False)

    def test_invalid_series_is_flat_invalid(self):
        assert B.compute_dollar_bias(valid=False, d1=zigzag(), h4=zigzag(), price=1, tier_a_pools=[], atr_h1=1)[0] == B.USD_FLAT_INVALID

    @pytest.mark.parametrize("pair,bias,need", [
        ("EURUSD", B.LONG, B.USD_DOWN), ("EURUSD", B.SHORT, B.USD_UP), ("XAUUSD", B.LONG, B.USD_DOWN),
        ("USDJPY", B.LONG, B.USD_UP), ("USDCAD", B.SHORT, B.USD_DOWN),
    ])
    def test_required_direction(self, pair, bias, need):
        assert B.required_dollar_direction(pair, bias) == need
        assert B.dollar_agrees(pair, bias, need)

    def test_agreement_modes(self):
        assert not B.dollar_agrees("EURUSD", B.LONG, B.USD_UP)
        assert not B.dollar_agrees("EURUSD", B.LONG, B.USD_FLAT)
        assert B.dollar_agrees("EURUSD", B.LONG, B.USD_FLAT, "permissive")
        assert not B.dollar_agrees("EURUSD", B.LONG, B.USD_FLAT_INVALID, "permissive")
        assert not B.dollar_agrees("EURUSD", B.FLAT, B.USD_DOWN)

    def test_gold_long_only(self):
        assert B.direction_permitted("XAUUSD", B.LONG) and not B.direction_permitted("XAUUSD", B.SHORT)
        assert B.direction_permitted("EURUSD", B.SHORT) and not B.direction_permitted("EURUSD", B.FLAT)
