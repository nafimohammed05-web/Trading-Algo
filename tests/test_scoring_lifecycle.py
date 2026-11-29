import pytest

from fx_engine.engine import lifecycle as L
from fx_engine.engine import scoring as SC

BASE = dict(tier="A", temporal="silver_bullet", nesting="h4_d1", divergence="confirmed", env="LRLR", disp_atr=2.6,
            dol_tier="A", rr=3.2, abs_bias=5, cost_share=0.03, path_obstructed=False)


def test_max_clips_to_100():
    s = SC.conviction_score(**BASE)
    assert sum(s.factors.values()) == 106 and s.total == 100 and s.passes


def test_typical_tier_c_fails_floor():
    s = SC.conviction_score(**{**BASE, "tier": "C", "temporal": "other", "nesting": "tf_s", "divergence": "absent",
                               "env": "NEUTRAL", "disp_atr": 1.6, "dol_tier": "B", "rr": 2.2, "abs_bias": 3, "cost_share": 0.08})
    assert s.total == 7 + 7 + 3 + 6 + 0 + 6 + 6 + 2 + 0 and not s.passes


def test_hrlr_floor_and_penalties():
    s = SC.conviction_score(**{**BASE, "env": "HRLR"})
    assert s.floor == 80 and s.total == 106 - 22          # env 12 -> -10
    s2 = SC.conviction_score(**{**BASE, "divergence": "contradicted", "path_obstructed": True})
    assert s2.total == 106 - 27 - 12


def test_score_never_negative():
    s = SC.conviction_score(tier="C", temporal="other", nesting="tf_s", divergence="contradicted", env="HRLR",
                            disp_atr=1.5, dol_tier="C", rr=1.0, abs_bias=3, cost_share=0.1, path_obstructed=True)
    assert s.total == 0 and not s.passes


@pytest.mark.parametrize("fn,args,exp", [
    (SC.displacement_pts, (1.5,), 6), (SC.displacement_pts, (2.5,), 10), (SC.displacement_pts, (1.49,), 0),
    (SC.target_pts, ("A", 3.0), 10), (SC.target_pts, ("B", 3.5), 6), (SC.target_pts, ("A", 2.5), 6), (SC.target_pts, ("A", 1.9), 0),
    (SC.bias_pts, (5,), 6), (SC.bias_pts, (4,), 4), (SC.bias_pts, (3,), 2), (SC.bias_pts, (2,), 0),
    (SC.cost_pts, (0.04,), 6), (SC.cost_pts, (0.05,), 3), (SC.cost_pts, (0.08,), 0),
])
def test_factor_edges(fn, args, exp):
    assert fn(*args) == exp


def test_size_and_runner_rules():
    assert SC.size_multiplier("A", "LRLR") == 1 and SC.size_multiplier("C", "NEUTRAL") == 0.5 and SC.size_multiplier("B", "HRLR") == 0.5
    assert SC.runner_allowed("A", "NEUTRAL", 60) and not SC.runner_allowed("B", "NEUTRAL", 74) and SC.runner_allowed("B", "NEUTRAL", 75)
    assert not SC.runner_allowed("C", "LRLR", 99) and not SC.runner_allowed("A", "HRLR", 99)


def test_swept_expiry_consumes_pool():
    assert L.swept_step(10, 12, False) == (L.SWEPT, False)
    assert L.swept_step(13, 12, False) == (L.ARMED, True)
    assert L.swept_step(11, 12, True) == (L.CONFIRMED, False)


def fate(**kw):
    o = L.PendingOrder("long", 1.1000, 100)
    d = dict(pos=101, bar_close=1.1010, low=1.1005, high=1.1015, array_far_edge=1.0990, dol_price=1.1100,
             in_window=True, cost_gate_ok=True, spread_lockout=False, flat_deadline=False)
    d.update(kw)
    return L.pending_fate(o, **d)


def test_fate_table():
    assert fate() == (L.PENDING, "resting")
    assert fate(low=1.0999) == (L.IN_TRADE, "filled")
    assert fate(bar_close=1.0985) == (L.ARMED, "adverse_body_close")
    assert fate(high=1.1100) == (L.ARMED, "dol_consumed")
    assert fate(in_window=False) == (L.ARMED, "window_closed")
    assert fate(pos=120) == (L.ARMED, "expired_stale")
    assert fate(cost_gate_ok=False) == (L.CONFIRMED, "cost_gate_cancel")
    assert fate(spread_lockout=True, low=1.0999) == (L.ARMED, "spread_lockout")
    assert fate(flat_deadline=True)[1] == "1530_cancel" and fate(kill_switch=True)[1] == "kill_switch"


def test_short_fill_and_adverse():
    o = L.PendingOrder("short", 1.1000, 0)
    base = dict(pos=1, array_far_edge=1.1010, dol_price=1.0900, in_window=True, cost_gate_ok=True,
                spread_lockout=False, flat_deadline=False)
    assert L.pending_fate(o, bar_close=1.0995, low=1.0990, high=1.1001, **base)[1] == "filled"


def test_fill_and_slippage():
    assert L.fill_treatment(5, 10) == "partial_as_full" and L.fill_treatment(6, 10) == "ok"
    assert L.slippage_fault(0.0004, 0.002) and not L.slippage_fault(0.0003, 0.002)
