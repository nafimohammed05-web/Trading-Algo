"""V1 label comparison: SCORE final state and the PILOT verdict (pure functions, no data)."""
from fx_engine.backtest import v1_replay as V


def _label(**kw):
    base = {f: "" for f in V.LABEL_FIELDS}
    base.update(id="L1", inst="EURUSD", tf="M5", session="2030-01-15", direction="short", expect="SETUP",
                sweep_bar_close_ny="2030-01-15 07:50")
    base.update(kw)
    return base


def _setup(final_state, trigger):
    return dict(inst="EURUSD", session="2030-01-15", direction="short", sweep_bar_close_ny="2030-01-15 07:50",
                pool_tier="A", pool_label="prev_day", pool_price=1.205, sweep_extreme=1.20545, displacement=None,
                arrays=None, selected=None, g7_skipped=[], final_state=final_state, final_trigger=trigger)


def test_score_accepts_pending():
    r = V.compare_one(_label(final_state="SCORE"), [_setup("PENDING", "order_placed")], 0.0002)
    assert r.ok, r.diffs


def test_score_accepts_score_floor_death():
    r = V.compare_one(_label(final_state="score"), [_setup("ARMED", "score_below_floor")], 0.0002)
    assert r.ok, r.diffs


def test_score_rejects_earlier_death():
    for trig in ("rr_insufficient", "stop_too_wide", "confirmed_lifetime_elapsed"):
        r = V.compare_one(_label(final_state="SCORE"), [_setup("ARMED", trig)], 0.0002)
        assert not r.ok and "final_state" in r.diffs[0]


def test_score_rejects_replaced_or_open():
    assert not V.compare_one(_label(final_state="SCORE"), [_setup("SWEPT", "replaced_by_later_sweep")], 0.0002).ok
    assert not V.compare_one(_label(final_state="SCORE"), [_setup(None, None)], 0.0002).ok


def test_exact_states_still_strict():
    assert V.compare_one(_label(final_state="PENDING"), [_setup("PENDING", "x")], 0.0002).ok
    assert not V.compare_one(_label(final_state="PENDING"), [_setup("ARMED", "score_below_floor")], 0.0002).ok
    assert V.compare_one(_label(final_state="ARMED"), [_setup("ARMED", "rr_insufficient")], 0.0002).ok


def test_pilot_verdict_never_passes():
    ok = [V.Result("a", True)] * 5
    line, code = V.verdict(ok, 5, True)
    assert code == 3 and line.startswith("PILOT, not a V1 pass")
    line, code = V.verdict(ok * 3 + [V.Result("b", True)] * 4, 19, True)
    assert code == 3


def test_full_verdicts():
    ok = [V.Result(str(i), True) for i in range(20)]
    assert V.verdict(ok, 20, True) == ("V1: ALL PASS and deterministic", 0)
    assert V.verdict(ok, 20, False)[1] == 1
    assert V.verdict(ok[:-1] + [V.Result("x", False, ["d"])], 20, True)[1] == 1
