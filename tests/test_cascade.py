"""Cascade driver tests: freeze caching, gate rejections with schema, happy path to a resting order and a fill."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fx_engine.config.params import EngineConfig
from fx_engine.engine import bias as BI
from fx_engine.engine import cascade as C
from fx_engine.engine import events as EV
from fx_engine.engine import primitives as P
from fx_engine.engine import targets as TG

ROWS = [
    (1.0980, 1.0990, 1.0975, 1.0985), (1.0985, 1.0992, 1.0980, 1.0988), (1.0988, 1.0994, 1.0970, 1.0975),
    (1.0975, 1.0990, 1.0965, 1.0985), (1.0985, 1.0995, 1.0975, 1.0990), (1.0990, 1.0996, 1.0980, 1.0992),
    (1.0992, 1.1006, 1.0990, 1.1004), (1.1004, 1.1008, 1.0985, 1.0990), (1.0990, 1.0992, 1.0970, 1.0975),
    (1.0975, 1.0976, 1.0950, 1.0955), (1.0955, 1.0958, 1.0935, 1.0940),
    (1.0960, 1.0985, 1.0955, 1.0970),        # retraces into the gap CE 1.09805 -> fill
]
POOL = P.Pool("A", "high", 1.1000, 0, "prev_day")


def build(rows=ROWS, row0="2024-01-09 12:35", spread=0.00005, inst="EURUSD", **kw):
    start = pd.Timestamp("2024-01-09 06:00", tz="UTC")
    r0 = pd.Timestamp(row0, tz="UTC")
    n_lead = int((r0 - start) / pd.Timedelta(minutes=5))
    lead = [(1.0985, 1.0995, 1.0975, 1.0985)] * n_lead
    allr = lead + list(rows)
    idx = pd.date_range(start, periods=len(allr), freq="5min", tz="UTC")
    bars = pd.DataFrame(allr, columns=["mid_open", "mid_high", "mid_low", "mid_close"], index=idx)
    bars["spread"] = spread
    barc = bars[["mid_open", "mid_high", "mid_low", "mid_close"]].resample("15min").agg(
        {"mid_open": "first", "mid_high": "max", "mid_low": "min", "mid_close": "last"}).dropna()
    m1i = pd.date_range(start, idx[-1] + pd.Timedelta(minutes=5), freq="1min", tz="UTC", inclusive="left")
    n = len(bars)
    empty = bars.iloc[:0][["mid_open", "mid_high", "mid_low", "mid_close"]]
    data = C.InstrumentData(
        inst=inst, tf_s="M5", bars=bars, barc=barc, h1=empty, h4=empty, d1=empty, atr_s=P.atr(bars, 14),
        atr15_at=np.full(n, 0.004), atrh1_at=np.full(n, 0.004),
        m1_spread=pd.Series(spread, index=m1i), m1_snorm=pd.Series(0.00005, index=m1i), dxy=None,
        gbp_per_quote=lambda t: 0.79, **kw)
    return data


def hook(bias=BI.SHORT, dxy=BI.USD_UP, dol=1.0900, B=-5.0, counter=None):
    def f(i, t):
        if counter is not None:
            counter.append(t)
        return dict(bias=BI.BiasResult(bias, B, {}), dxy_bias=dxy, dxy_B=3.0,
                    dol=None if dol is None else TG.DOL(dol, "A", "prev_day"))
    return f


def run(data, **kw):
    c = C.Cascade(data, EngineConfig(), stage1_hook=kw.pop("stage1_hook", hook()), extra_pools=[POOL], **kw)
    c.run()
    return c


class TestHappyPath:
    def test_order_placed_with_all_gates_and_then_filled(self):
        c = run(build())
        placed = [e for e in c.events if e["type"] == "order_placed"]
        assert len(placed) == 1
        e = placed[0]
        assert e["direction"] == "short" and e["tier"] == "A" and e["config_hash"] == c.hash
        assert set(e["gates"]) == {f"G{k}" for k in range(1, 11)}
        assert e["rr"] >= 2 and e["score"] >= 60
        seq = [t["to_state"] for t in c.transitions]
        assert seq[0] == "ARMED" and seq[-4:] == ["SWEPT", "CONFIRMED", "PENDING", "IN_TRADE"]
        assert any(x["type"] == "order_filled" for x in c.events)
        assert c.sess.open_trade and c.sess.morning_traded

    def test_sizing_respects_unleveraged_notional_cap(self):
        c = run(build(ROWS[:11]))                       # stop before the fill bar
        o = c.order
        assert c.state == "PENDING" and o is not None
        assert o.notional_gbp <= 10_000 + 1e-6
        assert o.entry_lit < o.entry and o.stop_lit > o.stop          # spread inside for a short
        assert o.ladder.tp1 < o.entry and o.ladder.runner is not None

    def test_frozen_bias_computed_once_per_session(self):
        calls = []
        c = run(build(), stage1_hook=hook(counter=calls))
        assert len(calls) == 1
        assert calls[0] == pd.Timestamp("2024-01-09 07:00", tz="UTC")       # first bar closing at/after 02:00 NY


class TestRejections:
    def rows(self, c, gate):
        return [r for r in c.rej.rows if r["gate"] == gate]

    def test_schema(self):
        c = run(build(), stage1_hook=hook(dxy=BI.USD_DOWN))
        r = self.rows(c, "G2")
        assert r and r[0]["reason"] == "dollar_disagrees"
        assert {"gate", "inst", "bar_time", "config_hash"} <= set(r[0]) and r[0]["config_hash"] == c.hash
        assert not any(e["type"] == "order_placed" for e in c.events)

    def test_flat_bias_stays_dormant(self):
        c = run(build(), stage1_hook=hook(bias=BI.FLAT, B=0.0))
        assert self.rows(c, "G2")[0]["reason"] == "bias_flat" and c.state == "DORMANT" and not c.events

    def test_gold_short_not_permitted(self):
        c = run(build(inst="XAUUSD"), stage1_hook=hook(bias=BI.SHORT, dxy=BI.USD_UP))
        assert self.rows(c, "G1")[0]["reason"] == "direction_not_permitted"
        assert not any(e["type"] == "order_placed" for e in c.events)

    def test_no_dol_is_rejected(self):
        c = run(build(), stage1_hook=hook(dol=None))
        assert self.rows(c, "G2")[0]["reason"] == "no_dol"

    def test_kill_switch(self):
        c = C.Cascade(build(), EngineConfig(), stage1_hook=hook(), extra_pools=[POOL], kill_switch=True)
        c.run()
        assert self.rows(c, "G1")[0]["reason"] == "operator_kill_switch" and not c.events

    def test_outside_window_lunch(self):
        rows0 = "2024-01-09 17:05"            # 12:05 NY: NY lunch (blocked)
        c = run(build(row0=rows0))
        assert any(r["reason"].startswith("blocked_lunch") for r in self.rows(c, "G3"))
        assert not any(e["type"] == "order_placed" for e in c.events)

    def test_event_blackout_blocks(self):
        d = build()
        ph = pd.Series(EV.PRE, index=d.m1_spread.index, dtype=object)
        d.event_phase = ph
        c = run(d)
        assert self.rows(c, "G4")[0]["reason"] == "event_pre" and not c.events

    def test_escalation_blocks_session(self):
        d = build()
        d.blocked_sessions = {pd.Timestamp("2024-01-09")}
        c = run(d)
        assert self.rows(c, "G4")[0]["reason"] == "escalation_two_events_90min" and not c.events

    def test_cost_gate_defers_and_never_places(self):
        c = run(build(spread=0.0006))             # spread 12 x s_norm 0.00005
        assert any(r["gate"] == "G10" for r in c.rej.rows)
        assert not any(e["type"] == "order_placed" for e in c.events)

    def test_daily_halt(self):
        led = C.RiskLedger()
        led.record(pd.Timestamp("2024-01-09"), pd.Timestamp("2024-01-09 10:00", tz="UTC"), -2.0)
        c = run(build(), ledger=led)
        assert any(r["reason"] == "daily_halt" for r in self.rows(c, "G9"))
        assert any(e["type"] == "circuit_breaker" and e["trigger"] == "daily_halt" for e in c.events)
        assert c.state == "HALTED" and not any(e["type"] == "order_placed" for e in c.events)

    def test_portfolio_max_positions(self):
        cfg = EngineConfig()
        pf = C.Portfolio(cfg, 10_000.0, positions={"A": 1.0, "B": 1.0})
        c = C.Cascade(build(), cfg, stage1_hook=hook(), extra_pools=[POOL], portfolio=pf)
        c.run()
        assert any(r["reason"] == "max_positions" for r in self.rows(c, "G9"))

    def test_pm_sb_after_morning_trade_rejected(self):
        d = build(row0="2024-01-09 19:05")        # 14:05 NY: PM silver bullet
        c = C.Cascade(d, EngineConfig(), stage1_hook=hook(), extra_pools=[POOL])
        c.run(start="2024-01-09 06:00")
        c2 = C.Cascade(d, EngineConfig(), stage1_hook=hook(), extra_pools=[POOL])
        c2.sess = None
        # simulate a morning trade having happened before the PM window
        c2.on_bar_close(20)
        c2.sess.morning_traded = True
        c2.run(start="2024-01-09 18:00")
        assert any(r["reason"] == "pm_sb_after_morning_trade" for r in c2.rej.rows)


class TestSessionRollover:
    def test_state_resets_each_session(self):
        d = build()
        c = run(d)
        assert c.sess.date == pd.Timestamp("2024-01-09")
        c.on_bar_close(len(d.bars) - 1)
        assert c.state in ("IN_TRADE", "DORMANT", "ARMED") and c.sess.date == pd.Timestamp("2024-01-09")
        # next session: bar after 17:00 NY
        extra = d.bars.iloc[[-1]].copy()
        extra.index = [pd.Timestamp("2024-01-09 22:05", tz="UTC")]
        d.bars = pd.concat([d.bars, extra])
        d.atr_s = P.atr(d.bars, 14)
        d.atr15_at = np.append(d.atr15_at, 0.004)
        d.atrh1_at = np.append(d.atrh1_at, 0.004)
        c.idx = d.bars.index
        c.on_bar_close(len(d.bars) - 1)
        assert c.sess.date == pd.Timestamp("2024-01-10") and c.state == "DORMANT" and not c.sess.froze


class TestPmSilverBullet:
    def test_pm_requires_an_am_setup_and_logs_reason(self):
        c = C.Cascade(build(row0="2024-01-09 19:05"), EngineConfig(), stage1_hook=hook(), extra_pools=[POOL])
        c.run()
        assert any(r["reason"] == "pm_sb_no_valid_am_setup" for r in c.rej.rows)
        assert not any(e["type"] == "order_placed" for e in c.events)

    def test_pm_places_half_size_when_am_valid_and_dol_untouched(self):
        c = C.Cascade(build(row0="2024-01-09 19:05"), EngineConfig(), stage1_hook=hook(), extra_pools=[POOL])
        c.on_bar_close(20)
        c.sess.orders_placed = 1                      # an AM sequence passed stages 1-6 but produced no fill
        c.run(start="2024-01-09 18:00")
        placed = [e for e in c.events if e["type"] == "order_placed"]
        assert len(placed) == 1 and c.order.is_pm and c.order.size_mult == 0.5
