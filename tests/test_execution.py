"""M4: bid/ask fill simulator, ladder execution, stop rules, liquidation, trade record, cascade integration (offline)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fx_engine.config.params import EngineConfig
from fx_engine.engine import cascade as C
from fx_engine.engine import execution as X
from fx_engine.engine import targets as TG
from fx_engine.engine.cascade import Order

CFG = EngineConfig()
T0 = pd.Timestamp("2024-01-09 13:30", tz="UTC")


def row(bid=None, ask=None, **kw):
    """bid/ask given as (o,h,l,c)."""
    r = {}
    for side, v in (("bid", bid), ("ask", ask)):
        for k, x in zip(("open", "high", "low", "close"), v):
            r[f"{side}_{k}"] = x
    r.update(kw)
    return pd.Series(r)


def flat_row(mid, spread=0.0002):
    h = spread / 2
    return row((mid - h,) * 4, (mid + h,) * 4)


def short_order(tp=(1.0976, 1.0950, 1.0900), pcts=(0.5, 0.25, 0.25), qty=10_000.0):
    lad = TG.Ladder(tp[0], pcts[0], tp[1], pcts[1], tp[2] if pcts[2] else None, pcts[2])
    return Order("EURUSD", "short", 1.1000, 1.1010, 1.0999, 1.1011, qty, 0, "E1", 1.1005, 1.0900, 70, "A", "NEUTRAL", lad, 1.0,
                 9000.0, {})


def long_order(qty=10_000.0):
    lad = TG.Ladder(1.1024, 0.5, 1.1050, 0.5, None, 0.0)
    return Order("EURUSD", "long", 1.1000, 1.0990, 1.1001, 1.0989, qty, 0, "E1", 1.0995, 1.1100, 70, "A", "NEUTRAL", lad, 1.0,
                 9000.0, {})


def pos(order, fill=None, atr=0.002, seed=1, **kw):
    fill = order.entry_lit if fill is None else fill
    return X.Position(order, T0, fill, 0.0002, atr, CFG, np.random.default_rng(seed), 0.79, **kw)


def t(k):
    return T0 + pd.Timedelta(minutes=k)


class TestEntryFill:
    def test_short_sells_at_bid_limit(self):
        o = short_order()
        assert X.simulate_entry_fill(o, row((1.0990,) * 4, (1.0992,) * 4)) is None          # bid never reached 1.0999
        r = row((1.0990, 1.1002, 1.0988, 1.0995), (1.0992, 1.1004, 1.0990, 1.0997))
        assert X.simulate_entry_fill(o, r) == pytest.approx(1.0999)
        gap = row((1.1010, 1.1012, 1.1008, 1.1010), (1.1012, 1.1014, 1.1010, 1.1012))
        assert X.simulate_entry_fill(o, gap) == pytest.approx(1.1010)                       # gap up: better price

    def test_long_buys_at_ask_limit(self):
        o = long_order()
        assert X.simulate_entry_fill(o, row((1.1010,) * 4, (1.1012,) * 4)) is None
        r = row((1.1008, 1.1010, 1.0998, 1.1002), (1.1010, 1.1012, 1.1000, 1.1004))
        assert X.simulate_entry_fill(o, r) == pytest.approx(1.1001)
        gap = row((1.0990,) * 4, (1.0992,) * 4)
        assert X.simulate_entry_fill(o, gap) == pytest.approx(1.0992)                       # gap down: better price


class TestLadderShort:
    def test_full_run_tp1_tp2_runner_and_stop_progression(self):
        p = pos(short_order())
        # tp literal (short exits on ask): tp1 1.0977, tp2 1.0951, runner 1.0901
        assert p.on_m1(t(1), flat_row(1.0990)) == []
        ev = p.on_m1(t(2), row((1.0980, 1.0981, 1.0970, 1.0972), (1.0982, 1.0983, 1.0972, 1.0974)))   # ask_low 1.0972 <= 1.0977
        assert [e["type"] for e in ev] == ["stop_adjustment"] and ev[0]["new"] == pytest.approx(1.0999) and ev[0]["reason"] == "tp1_breakeven"
        assert p.stop == pytest.approx(1.0999) and not p.closed
        ev = p.on_m1(t(3), row((1.0960, 1.0961, 1.0948, 1.0949), (1.0962, 1.0963, 1.0950, 1.0951)))     # ask_low 1.0950 <= 1.0951
        assert ev[0]["new"] == pytest.approx(1.0977) and ev[0]["reason"] == "tp2_trail_to_tp1"
        ev = p.on_m1(t(4), row((1.0910, 1.0911, 1.0898, 1.0899), (1.0912, 1.0913, 1.0900, 1.0901)))     # ask_low 1.0900 <= 1.0901
        assert p.closed and ev[-1]["type"] == "trade_closed" and ev[-1]["reason"] == "runner"
        r = p.rec
        assert [x["name"] for x in r.tranches] == ["tp1", "tp2", "runner"]
        assert r.exit_reason == "runner" and r.realised_r > 2 and r.pnl_gbp > 0 and r.slippage == 0.0

    def test_realised_r_arithmetic(self):
        p = pos(short_order(pcts=(1.0, 0.0, 0.0), tp=(1.0951, 1.0950, 1.0900)))
        p.on_m1(t(1), row((1.0960, 1.0961, 1.0948, 1.0949), (1.0962, 1.0963, 1.0950, 1.0951)))
        R = 1.1011 - 1.0999
        assert p.closed and p.rec.exit_reason == "tp1"
        assert p.rec.realised_r == pytest.approx((1.0999 - 1.0952) / R)       # tp literal on the ask = tp + half spread

    def test_no_runner_two_tranche_ladder_closes_at_tp2(self):
        p = pos(short_order(pcts=(0.5, 0.5, 0.0)))
        p.on_m1(t(1), row((1.0980, 1.0981, 1.0970, 1.0972), (1.0982, 1.0983, 1.0972, 1.0974)))
        p.on_m1(t(2), row((1.0960, 1.0961, 1.0948, 1.0949), (1.0962, 1.0963, 1.0950, 1.0951)))
        assert p.closed and p.rec.exit_reason == "tp2"

    def test_gap_through_tp_fills_better(self):
        p = pos(short_order())
        p.on_m1(t(1), row((1.0960,) * 4, (1.0962,) * 4))           # open far below tp1 1.0977: fills at the open (ask 1.0962)
        assert p.rec.tranches[0]["price"] == pytest.approx(1.0962)


class TestStops:
    def test_stop_out_with_slippage_bounds_and_reason(self):
        p = pos(short_order(), seed=3)
        ev = p.on_m1(t(1), row((1.1005, 1.1015, 1.1004, 1.1012), (1.1007, 1.1017, 1.1006, 1.1014)))   # ask_high 1.1017 >= 1.1011
        assert p.closed and ev[-1]["reason"] == "stop"
        fill = p.rec.tranches[0]["price"]
        assert 1.1011 <= fill <= 1.1011 + 0.15 * 0.002 + 1e-12            # adverse, within max slippage
        assert -1.3 < p.rec.realised_r < -1.0 and p.rec.slippage == pytest.approx(fill - 1.1011)

    def test_gap_through_stop_fills_at_open(self):
        p = pos(short_order(), seed=0)
        p.on_m1(t(1), row((1.1030,) * 4, (1.1032,) * 4))
        assert p.rec.tranches[0]["price"] >= 1.1032

    def test_stop_checked_before_target_on_same_bar(self):
        p = pos(short_order())
        p.on_m1(t(1), row((1.0990, 1.1015, 1.0970, 1.0990), (1.0992, 1.1017, 1.0972, 1.0992)))     # both touched
        assert p.rec.exit_reason == "stop"

    def test_breakeven_stop_after_tp1_then_exit_flat(self):
        p = pos(short_order())
        p.on_m1(t(1), row((1.0980, 1.0981, 1.0970, 1.0972), (1.0982, 1.0983, 1.0972, 1.0974)))      # tp1 -> stop 1.0999
        p.on_m1(t(2), row((1.0995, 1.1000, 1.0994, 1.0998), (1.0997, 1.1002, 1.0996, 1.1000)))      # ask_high 1.1002 >= 1.0999
        assert p.closed and p.rec.exit_reason == "stop"
        assert -0.3 < p.rec.realised_r  # first half banked ~+0.9R of total, remainder ~0

    def test_same_bar_as_fill_only_checks_stop(self):
        p = pos(short_order())
        assert p.on_m1(t(0), row((1.0980, 1.0981, 1.0970, 1.0972), (1.0982, 1.0983, 1.0972, 1.0974)), same_bar_as_fill=True) == []
        assert p.remaining == 10_000.0                                   # tp not taken on the fill bar

    def test_stop_never_moves_against_position(self):
        for d, old, new in (("short", 1.1011, 1.1020), ("long", 1.0989, 1.0980)):
            with pytest.raises(ValueError):
                TG.validate_stop_move(d, old, new)
        # managed_stop never loosens either
        assert TG.managed_stop("short", 1.0999, 1.0977, 1.0990, True, False) == 1.0990


class TestForcedExits:
    def test_compliance_flat_closes_at_market(self):
        p = pos(short_order(), seed=5)
        ev = p.on_m1(t(1), row((1.1000, 1.1001, 1.0999, 1.1000), (1.1002, 1.1003, 1.1001, 1.1002)), liquidate=True)
        assert p.closed and p.rec.exit_reason == "compliance_flat" and any(e["type"] == "compliance_flat" for e in ev)
        assert p.rec.tranches[0]["price"] >= 1.1002                      # buys at the ask, adverse slippage

    def test_circuit_breaker_exit_reason(self):
        p = pos(long_order(), seed=5)
        ev = p.on_m1(t(1), flat_row(1.1000), halt=True)
        assert p.closed and p.rec.exit_reason == "circuit_breaker" and any(e["type"] == "circuit_breaker_exit" for e in ev)

    def test_re_entry_stop_reason(self):
        p = pos(short_order(), is_reentry=True)
        p.on_m1(t(1), row((1.1005, 1.1015, 1.1004, 1.1012), (1.1007, 1.1017, 1.1006, 1.1014)))
        assert p.rec.exit_reason == "re_entry_stop"

    def test_record_fields(self):
        p = pos(short_order())
        p.on_m1(t(1), row((1.1005, 1.1015, 1.1004, 1.1012), (1.1007, 1.1017, 1.1006, 1.1014)))
        d = p.rec.to_dict()
        for k in ("entry_time", "entry_price", "stop", "tp1", "tp2", "runner", "fill_spread", "slippage", "realised_r", "exit_reason"):
            assert k in d
        assert d["entry_price"] == pytest.approx(1.0999) and d["stop"] == pytest.approx(1.1011) and d["fill_spread"] == pytest.approx(0.0002)


class TestLongSide:
    def test_long_exits_on_bid(self):
        p = pos(long_order())
        # tp1 literal (bid) = 1.1024 - 0.0001 = 1.1023
        p.on_m1(t(1), row((1.1010, 1.1024, 1.1009, 1.1022), (1.1012, 1.1026, 1.1011, 1.1024)))       # bid_high 1.1024 >= 1.1023
        assert p.rec.tranches[0]["name"] == "tp1" and p.stop == pytest.approx(1.1001)
        p.on_m1(t(2), row((1.1000, 1.1002, 1.0999, 1.1000), (1.1002, 1.1004, 1.1001, 1.1002)))      # bid_low 1.0999 <= 1.1001
        assert p.closed and p.rec.exit_reason == "stop"


# ---------------------------------------------------------------- cascade integration (M1 simulator)
def m1_from(bars: pd.DataFrame, spread=0.00005) -> pd.DataFrame:
    rows, idx = [], []
    h = spread / 2
    for t0, r in bars.iterrows():
        o, hi, lo, c = r.mid_open, r.mid_high, r.mid_low, r.mid_close
        legs = [(o, max(o, hi) if hi >= o else o, min(o, hi), hi), (hi, hi, lo, lo), (lo, c if c >= lo else lo, lo, c), (c, c, c, c), (c, c, c, c)]
        for k, (a, b, d, e) in enumerate(legs):
            b, d = max(a, b, d, e), min(a, b, d, e)
            rows.append(dict(bid_open=a - h, bid_high=b - h, bid_low=d - h, bid_close=e - h,
                             ask_open=a + h, ask_high=b + h, ask_low=d + h, ask_close=e + h,
                             mid_open=a, mid_high=b, mid_low=d, mid_close=e, spread=spread))
            idx.append(t0 + pd.Timedelta(minutes=k))
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx))


def run_with_m1(extra_rows, fill_row=None):
    import sys
    sys.path.insert(0, "tests")
    import test_cascade as TC
    rows = list(TC.ROWS) + extra_rows
    if fill_row is not None:
        rows[11] = fill_row
    d = TC.build(rows)
    d.m1 = m1_from(d.bars)
    d.m1_spread = d.m1["spread"]
    d.m1_snorm = pd.Series(0.00005, index=d.m1.index)
    c = C.Cascade(d, EngineConfig(), stage1_hook=TC.hook(), extra_pools=[TC.POOL])
    c.run()
    return c


class TestCascadeIntegration:
    def test_full_trade_to_runner_and_ledger(self):
        c = run_with_m1([(1.0970, 1.0971, 1.0950, 1.0955),    # tp1 region
                         (1.0955, 1.0956, 1.0935, 1.0940),    # tp2 region
                         (1.0940, 1.0941, 1.0890, 1.0895)])   # runner region (DOL 1.0900)
        assert len(c.trades) == 1
        tr = c.trades[0]
        assert tr.exit_reason in ("tp1", "tp2", "runner") and tr.realised_r > 0 and tr.direction == "short"
        assert any(e["type"] == "stop_adjustment" for e in c.events) or tr.exit_reason == "tp1"
        assert c.ledger.daily[pd.Timestamp("2024-01-09")] == pytest.approx(tr.realised_r)
        assert c.state == "ARMED" and "EURUSD" not in c.portfolio.positions and not c.sess.open_trade

    def test_stop_out_sets_stopout_and_negative_r(self):
        c = run_with_m1([(1.0970, 1.1030, 1.0969, 1.1025)], fill_row=(1.0960, 1.0985, 1.0975, 1.0980))   # rips through the stop 1.1010
        assert len(c.trades) == 1 and c.trades[0].exit_reason == "stop" and c.trades[0].realised_r < 0
        assert c.sess.stopouts == 1 and c.ledger.daily[pd.Timestamp("2024-01-09")] < 0

    def test_two_stopouts_trigger_daily_halt(self):
        c = run_with_m1([(1.0970, 1.1030, 1.0969, 1.1025)], fill_row=(1.0960, 1.0985, 1.0975, 1.0980))
        c.ledger.record(pd.Timestamp("2024-01-09"), pd.Timestamp("2024-01-09 14:00", tz="UTC"), -1.5)
        c._check_halt(pd.Timestamp("2024-01-09 14:05", tz="UTC"))
        assert c.state == "HALTED" and any(e["type"] == "circuit_breaker" for e in c.events)

    def test_weekly_halt_persists_next_session(self):
        led = C.RiskLedger()
        led.record(pd.Timestamp("2024-01-08"), pd.Timestamp("2024-01-08 15:00", tz="UTC"), -5.2)
        assert led.halted(pd.Timestamp("2024-01-09"), pd.Timestamp("2024-01-09 13:00", tz="UTC"), CFG) == "weekly_halt"
        assert led.halted(pd.Timestamp("2024-01-16"), pd.Timestamp("2024-01-16 13:00", tz="UTC"), CFG) is None      # next week

    def test_corr_cap_blocks_second_position(self):
        idx = pd.date_range("2024-01-01", periods=200, freq="1h", tz="UTC")
        rng = np.random.default_rng(1)
        a = pd.Series(1.1 + np.cumsum(rng.normal(0, 0.001, 200)), index=idx)
        pf = C.Portfolio(CFG, 10_000.0, positions={"GBPUSD": 100.0}, directions={"GBPUSD": "long"},
                         h1={"EURUSD": a, "GBPUSD": a * 1.2})
        assert pf.allows("EURUSD", 100.0, idx[-1] + pd.Timedelta(hours=1), "long").startswith("correlation_cap")
        pf.h1["GBPUSD"] = pd.Series(1.3 + np.cumsum(np.random.default_rng(9).normal(0, 0.001, 200)), index=idx)
        assert pf.allows("EURUSD", 100.0, idx[-1] + pd.Timedelta(hours=1), "long") is None

    def test_directional_imbalance_is_warning_only(self):
        pf = C.Portfolio(CFG, 100_000.0, positions={"X": 1000.0}, directions={"X": "long"})
        assert pf.allows("Y", 5000.0, None, "long") is None
        assert pf.warnings and pf.warnings[0]["warning"] == "net_exposure_imbalance"
