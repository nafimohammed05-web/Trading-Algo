"""M4 package plumbing: V1 no-mid-fill test, reports, sensitivity surface, null model, V1 replay compare.  Synthetic data only."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fx_engine.backtest import costmodel, null_model, reports, sensitivity, v1_replay
from fx_engine.engine import primitives as P
from fx_engine.engine.execution import TradeRecord
from tests.test_cascade import build, run


def synth(days=5, spread=0.0002, seed=3):
    idx = pd.date_range("2024-01-08 00:00", periods=days * 1440, freq="1min", tz="UTC")
    rng = np.random.default_rng(seed)
    mid = 1.10 + np.cumsum(rng.normal(0, 0.00012, len(idx)))
    o = mid
    c = np.r_[mid[1:], mid[-1]]
    h = np.maximum(o, c) + 0.00003
    l = np.minimum(o, c) - 0.00003
    m1 = pd.DataFrame(index=idx)
    for side, off in (("bid", -spread / 2), ("ask", spread / 2), ("mid", 0.0)):
        m1[f"{side}_open"], m1[f"{side}_high"], m1[f"{side}_low"], m1[f"{side}_close"] = o + off, h + off, l + off, c + off
    bars = m1[[f"mid_{x}" for x in ("open", "high", "low", "close")]].resample("5min").agg(
        {"mid_open": "first", "mid_high": "max", "mid_low": "min", "mid_close": "last"})
    return bars, P.atr(bars, 14), m1


def trade(r, direction="long", **kw):
    t = TradeRecord(inst="EURUSD", direction=direction, entry_time="2024-01-09 07:00:00+00:00", entry_price=1.1, stop=1.099,
                    tp1=1.102, tp2=None, runner=None, qty=1.0, fill_spread=0.0001, slippage=0.0, realised_r=r, pnl_gbp=r * 10,
                    exit_reason="tp1" if r > 0 else "stop", tier="A", array="E1")
    for k, v in kw.items():
        setattr(t, k, v)
    return t


class TestNoMidFills:
    def test_null_model_fills_are_side_correct(self):
        bars, atr, m1 = synth()
        trades = null_model.run_null_model(bars, atr, m1, "EURUSD", n=15, seed=1, stop_atr_mult=2.0)
        assert len(trades) >= 10
        assert costmodel.check_no_mid_fills(trades, m1, max_slip_by_trade={t.entry_time: 1.0 for t in trades}) == []

    def test_tampered_mid_fill_is_caught(self):
        bars, atr, m1 = synth()
        trades = null_model.run_null_model(bars, atr, m1, "EURUSD", n=5, seed=2, stop_atr_mult=2.0)
        t = trades[0]
        row = m1.loc[pd.Timestamp(t.entry_time).floor("min")]
        t.entry_price = float((row["ask_low"] + row["bid_low"]) / 2)                 # a mid fill (long) / wrong side
        v = costmodel.check_no_mid_fills([t], m1)
        assert v and v[0].leg == "entry"

    def test_exit_on_wrong_side_is_caught(self):
        bars, atr, m1 = synth()
        t = null_model.run_null_model(bars, atr, m1, "EURUSD", n=3, seed=5, stop_atr_mult=2.0)[0]
        q = t.tranches[-1]
        row = m1.loc[pd.Timestamp(q["time"]).floor("min")]
        q["price"] = float(row["ask_high"] + 0.01) if t.direction == "long" else float(row["bid_low"] - 0.01)
        assert any(v.leg == q["name"] for v in costmodel.check_no_mid_fills([t], m1, max_slip_by_trade={t.entry_time: 0.0}))


class TestNullModel:
    def test_deterministic_for_seed(self):
        bars, atr, m1 = synth()
        a = null_model.run_null_model(bars, atr, m1, "EURUSD", n=10, seed=7, stop_atr_mult=2.0)
        b = null_model.run_null_model(bars, atr, m1, "EURUSD", n=10, seed=7, stop_atr_mult=2.0)
        c = null_model.run_null_model(bars, atr, m1, "EURUSD", n=10, seed=8, stop_atr_mult=2.0)
        assert [(x.entry_time, x.direction, x.realised_r) for x in a] == [(x.entry_time, x.direction, x.realised_r) for x in b]
        assert [x.entry_time for x in a] != [x.entry_time for x in c]

    def test_gold_is_long_only(self):
        bars, atr, m1 = synth()
        assert {t.direction for t in null_model.run_null_model(bars, atr, m1, "XAUUSD", n=12, seed=4, stop_atr_mult=2.0)} == {"long"}

    def test_trades_close_flat_by_1655_ny(self):
        bars, atr, m1 = synth()
        for t in null_model.run_null_model(bars, atr, m1, "EURUSD", n=12, seed=9, stop_atr_mult=40.0):     # huge stop/target: exits by flat
            ny = pd.Timestamp(t.exit_time).tz_convert("America/New_York")
            assert (ny.hour, ny.minute) <= (16, 55)


class TestReports:
    def test_numbers(self):
        rep = reports.performance_report([trade(2.0), trade(-1.0), trade(-1.0), trade(1.0)])
        assert rep["n_trades"] == 4 and rep["win_rate"] == 0.5 and rep["total_r"] == 1.0
        assert rep["expectancy_r"] == pytest.approx(0.25) and rep["max_drawdown_r"] == 2.0 and rep["longest_losing_streak"] == 2
        assert rep["profit_factor"] == pytest.approx(1.5) and rep["by_exit_reason"] == {"tp1": 2, "stop": 2}

    def test_counts_only_mode_has_no_pnl_fields(self):
        rep = reports.performance_report([trade(2.0), trade(-1.0)], include_expectancy=False)
        assert rep["n_trades"] == 2 and "expectancy_r" not in rep and "total_r" not in rep and "pnl_gbp" not in rep

    def test_empty(self):
        assert reports.performance_report([]) == {"n_trades": 0}


class TestSensitivity:
    SAMPLES = [dict(spread=0.0001, s_norm=0.0001, R=0.0008, entry=1.1, stop=1.0992), dict(spread=0.0001, s_norm=0.0001, R=0.0030, entry=1.1, stop=1.097),
               dict(spread=0.0001, s_norm=0.0001, R=0.0012, entry=1.1, stop=1.0988)]

    def test_pass_rate_falls_with_spread_and_commission(self):
        rows = {(r["spread_mult"], r["k_commission"]): r["passed"] for r in sensitivity.cost_pass_surface(self.SAMPLES, [0.5, 1.0, 3.0], [0.0, 0.0002])}
        assert rows[(0.5, 0.0)] >= rows[(1.0, 0.0)] >= rows[(3.0, 0.0)]
        assert rows[(1.0, 0.0)] >= rows[(1.0, 0.0002)]
        assert rows[(1.0, 0.0)] == 2                            # R of 12 and 30 pips clear 10% at a 1-pip spread; 8 pips does not

    def test_reprice_identity_at_one(self):
        t = trade(2.0)
        t.tranches = [dict(name="tp1", qty=1.0, price=1.102, time="2024-01-09 08:00:00+00:00")]
        out = sensitivity.reprice_surface([t], [1.0, 2.0])
        assert out[0]["mean_r"] == pytest.approx(2.0, abs=1e-9) and out[1]["mean_r"] < out[0]["mean_r"]


def confirmed(c):
    return next(x for x in c.setup_log if x["displacement"] and x["selected"])


class TestV1Replay:
    def label_from(self, s, **over):
        d = s["displacement"]
        row = {k: "" for k in v1_replay.LABEL_FIELDS}
        row.update(id="L1", inst=s["inst"], tf=s["tf"], session=s["session"], direction=s["direction"], expect="SETUP",
                   pool_tier=s["pool_tier"], pool_label=s["pool_label"], pool_price=f"{s['pool_price']:.5f}",
                   sweep_bar_close_ny=s["sweep_bar_close_ny"], sweep_extreme=f"{s['sweep_extreme']:.5f}", disp_kind=d["kind"],
                   disp_detect_bar_close_ny=d["detect_bar_close_ny"], leg_start_ny=d["leg_start_ny"], leg_end_ny=d["leg_end_ny"],
                   d2="Y", d3="Y", array_rank=s["selected"]["rank"], array_entry=f"{s['selected']['entry']:.5f}",
                   array_stop=f"{s['selected']['stop']:.5f}", g7="pass", final_state=s["final_state"])
        row.update(over)
        return row

    def test_setup_log_populated_and_labels_round_trip(self):
        c = run(build())
        assert c.setup_log, "cascade must record setups"
        s = confirmed(c)
        assert s["displacement"] and s["selected"] and s["arrays"] and s["pool_tier"] == "A"
        res = v1_replay.compare([self.label_from(s)], c.setup_log)
        assert res[0].ok, res[0].diffs

    def test_mismatches_are_reported(self):
        s = confirmed(run(build()))
        bad = v1_replay.compare([self.label_from(s, sweep_extreme="9.99999"), self.label_from(s, array_rank="E2" if s["selected"]["rank"] != "E2" else "E1")],
                                run(build()).setup_log)
        assert not bad[0].ok and "sweep_extreme" in bad[0].diffs[0]
        assert not bad[1].ok and "array_rank" in bad[1].diffs[0]

    def test_wrong_sweep_time_has_no_match(self):
        c = run(build())
        r = v1_replay.compare([self.label_from(confirmed(c), sweep_bar_close_ny="2030-01-01 00:00")], c.setup_log)
        assert not r[0].ok and "no engine sweep" in r[0].diffs[0]

    def test_no_setup_label(self):
        c = run(build())
        s = confirmed(c)
        ok = v1_replay.compare([dict(self.label_from(s), expect="NO_SETUP", session="2000-01-01")], c.setup_log)
        assert ok[0].ok
        assert not v1_replay.compare([dict(self.label_from(s), expect="NO_SETUP")], c.setup_log)[0].ok

    def test_runs_are_deterministic(self):
        assert v1_replay.setups_hash(run(build()).setup_log) == v1_replay.setups_hash(run(build()).setup_log)

    def test_load_labels_roundtrip(self, tmp_path):
        p = tmp_path / "l.csv"
        p.write_text(",".join(v1_replay.LABEL_FIELDS) + "\nL1,EURUSD,M5,2024-01-09,short,SETUP" + "," * (len(v1_replay.LABEL_FIELDS) - 6) + "\n")
        rows = v1_replay.load_labels(p)
        assert rows[0]["id"] == "L1" and rows[0]["pool_price"] == ""
