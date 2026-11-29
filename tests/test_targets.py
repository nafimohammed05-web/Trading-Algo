"""DOL, K/P counting, ladder, stop management, re-entry, pyramiding (§9.3, §12) - offline."""
from __future__ import annotations

import pytest

from fx_engine.engine import bias as B
from fx_engine.engine import primitives as P
from fx_engine.engine import targets as T


def hi(price, tier="A", label=""):
    return P.Pool(tier, "high", price, 0, label)


def lo(price, tier="A", label=""):
    return P.Pool(tier, "low", price, 0, label)


class TestDOL:
    def test_nearest_by_distance_not_tier(self):
        pools = [hi(1.1100, "A", "prev_week"), hi(1.1030, "C", "swing"), hi(1.1060, "B", "equal")]
        d = T.select_dol(1.1000, "long", pools, atr_h1=0.001)
        assert d.level == 1.1030 and d.tier == "C"

    def test_short_uses_pools_below(self):
        pools = [lo(1.0900, "A"), lo(1.0950, "B"), hi(1.1100, "A")]
        assert T.select_dol(1.1000, "short", pools, 0.001).level == 1.0950

    def test_merge_within_020_atr_uses_outer_extreme(self):
        pools = [hi(1.1030, "C"), hi(1.10315, "A", "prev_day"), hi(1.1100, "A")]
        d = T.select_dol(1.1000, "long", pools, atr_h1=0.001)          # tol 0.0002
        assert d.level == 1.10315 and d.tier == "A" and len(d.members) == 2
        s = T.select_dol(1.1000, "short", [lo(1.0970, "C"), lo(1.09685, "B")], 0.001)
        assert s.level == 1.09685

    def test_chain_merge(self):
        pools = [hi(1.1030), hi(1.10315), hi(1.10330), hi(1.1050)]
        assert T.select_dol(1.1000, "long", pools, 0.001).level == 1.1033

    def test_none_when_no_pool(self):
        assert T.select_dol(1.1000, "long", [lo(1.09)], 0.001) is None
        assert T.select_dol(1.1000, "long", [hi(1.0990)], 0.001) is None

    def test_consumed_and_next(self):
        pools = [hi(1.1030), hi(1.1060), hi(1.1100)]
        d = T.select_dol(1.1000, "long", pools, 0.001)
        assert not T.dol_consumed(d, "long", 1.1030, 1.0990) and T.dol_consumed(d, "long", 1.1031, 1.0990)
        n = T.next_dol(1.1035, "long", pools, 0.001, d)
        assert n.level == 1.1060
        assert T.next_dol(1.1105, "long", pools, 0.001, T.select_dol(1.1000, "long", [hi(1.1100)], 0.001)) is None


class TestKP:
    def arr(self, d, lo_, hi_, tf="H1", filled=False):
        return T.PDArray("fvg", d, lo_, hi_, tf, filled)

    def test_k_counts_only_opposing_unfilled_on_path_h1plus(self):
        arrays = [
            self.arr("bear", 1.1020, 1.1030),                  # on path, opposing -> counts
            self.arr("bull", 1.1020, 1.1030),                  # supportive
            self.arr("bear", 1.0900, 1.0950),                  # behind price
            self.arr("bear", 1.1200, 1.1250),                  # beyond DOL
            self.arr("bear", 1.1040, 1.1050, tf="M15"),        # sub-TF_c
            self.arr("bear", 1.1040, 1.1050, filled=True),     # filled
            self.arr("bear", 1.1090, 1.1120),                  # overlaps the DOL edge -> counts
        ]
        assert T.count_opposing_arrays(arrays, "long", 1.1000, 1.1100) == 2
        assert T.count_opposing_arrays(arrays, "long", 1.1000, 1.1100, min_tf="H4") == 0

    def test_short_k_uses_bullish(self):
        arrays = [self.arr("bull", 1.0950, 1.0960), self.arr("bear", 1.0950, 1.0960)]
        assert T.count_opposing_arrays(arrays, "short", 1.1000, 1.0900) == 1

    def test_p_tier_ab_strictly_between(self):
        pools = [hi(1.1020, "A"), hi(1.1040, "B"), hi(1.1050, "C"), hi(1.1100, "A"), hi(1.0990, "A")]
        assert T.count_opposing_pools(pools, 1.1000, 1.1100) == 2       # DOL itself and tier C excluded

    def test_arrays_from_gaps(self):
        g1 = P.Gap("bear", 5, 1.10, 1.11, 1.105, 0.01, True)
        g2 = P.Gap("bull", 6, 1.10, 1.11, 1.105, 0.01, False)           # inadmissible
        g3 = P.Gap("bear", 7, 1.10, 1.11, 1.105, 0.01, True, through_pos=9)
        out = T.arrays_from_gaps([g1, g2, g3], "H1")
        assert [(a.direction, a.filled) for a in out] == [("bear", False), ("bear", True)]


class TestLadder:
    def test_long_with_runner_and_tp1_choice(self):
        # entry 1.1000, stop 1.0990 (R=0.001), DOL 1.1100 -> 2R=1.1020, q25=1.1025 -> tp1 = 1.1020
        L = T.build_ladder(1.1000, 1.0990, 1.1100, tier="A", env="NEUTRAL", score=70)
        assert L.tp1 == pytest.approx(1.1020) and L.tp2 == pytest.approx(1.1050) and L.runner == 1.1100
        assert (L.pct1, L.pct2, L.pct_r) == (0.5, 0.25, 0.25)

    def test_short_sign_is_correct(self):
        L = T.build_ladder(1.1000, 1.1010, 1.0900, tier="A", env="NEUTRAL", score=70)
        assert L.tp1 == pytest.approx(1.0980) and L.tp2 == pytest.approx(1.0950)

    def test_tp1_nearest_of_array_and_quadrant(self):
        arr = [T.PDArray("fvg", "bear", 1.1010, 1.1015, "H1")]
        L = T.build_ladder(1.1000, 1.0990, 1.1100, tier="A", env="NEUTRAL", score=70, arrays=arr)
        assert L.tp1 == pytest.approx(1.1010)
        # R huge: 2R beyond q25 -> q25 wins
        L = T.build_ladder(1.1000, 1.0900, 1.1100, tier="A", env="NEUTRAL", score=70)
        assert L.tp1 == pytest.approx(1.1025)

    @pytest.mark.parametrize("tier,env,score,runner", [("A", "NEUTRAL", 60, True), ("B", "NEUTRAL", 74, False),
                                                       ("B", "NEUTRAL", 75, True), ("C", "NEUTRAL", 99, False),
                                                       ("A", "HRLR", 99, False)])
    def test_runner_rule_merges_into_tp2(self, tier, env, score, runner):
        L = T.build_ladder(1.1000, 1.0990, 1.1100, tier=tier, env=env, score=score)
        assert (L.runner is not None) is runner
        assert (L.pct2, L.pct_r) == ((0.25, 0.25) if runner else (0.5, 0.0))

    def test_runner_prefers_closer_confluent_sd(self):
        sd = [1.1070, 1.1085]                                   # beyond tp2 1.1050, before DOL
        L = T.build_ladder(1.1000, 1.0990, 1.1100, tier="A", env="NEUTRAL", score=70, sd_levels=sd,
                           pool_prices=[1.10705], atr_h1=0.001)     # only 1.1070 confluent (tol 0.0002)
        assert L.runner == 1.1070
        L = T.build_ladder(1.1000, 1.0990, 1.1100, tier="A", env="NEUTRAL", score=70, sd_levels=sd, atr_h1=0.001)
        assert L.runner == 1.1100                               # empty space is not a target

    def test_sd_projection_formula(self):
        # long: A (origin) above B (sweep low): project upward from B
        lv = T.sd_projections(a=1.1010, b=1.1000)
        assert lv[0] == pytest.approx(1.1010) and lv[2] == pytest.approx(1.1020)
        sh = T.sd_projections(a=1.0990, b=1.1000)
        assert sh[0] == pytest.approx(1.0990) and sh[1] == pytest.approx(1.0985)

    def test_min_tranche_merges(self):
        L = T.build_ladder(1.1000, 1.0990, 1.1100, tier="A", env="NEUTRAL", score=70)
        m = T.apply_min_tranche(L, total_units=1000, min_units=300)       # runner 250 < 300
        assert m.runner is None and (m.pct2, m.pct_r) == (0.5, 0.0) and m.merges == ("runner->tp2",)
        m = T.apply_min_tranche(L, total_units=1000, min_units=100)
        assert m.merges == () and m.pct_r == 0.25
        m = T.apply_min_tranche(L, total_units=1000, min_units=600)
        assert m.pct1 == 1.0 and m.pct2 == 0.0 and "tp2->tp1" in m.merges


class TestStops:
    def test_progression_long(self):
        assert T.managed_stop("long", 1.1000, 1.1020, 1.0990, False, False) == 1.0990
        assert T.managed_stop("long", 1.1000, 1.1020, 1.0990, True, False) == 1.1000
        assert T.managed_stop("long", 1.1000, 1.1020, 1.1000, True, True) == 1.1020

    def test_progression_short(self):
        assert T.managed_stop("short", 1.1000, 1.0980, 1.1010, True, False) == 1.1000
        assert T.managed_stop("short", 1.1000, 1.0980, 1.1000, True, True) == 1.0980

    def test_never_widens(self):
        assert T.managed_stop("long", 1.1000, 1.1020, 1.1030, True, False) == 1.1030      # already tighter
        with pytest.raises(ValueError):
            T.validate_stop_move("long", 1.0990, 1.0980)
        with pytest.raises(ValueError):
            T.validate_stop_move("short", 1.1010, 1.1020)
        T.validate_stop_move("long", 1.0990, 1.1000)


class TestRules:
    def test_reentry(self):
        ok = dict(reentries_used=0, dol_unbreached=True, bias_unchanged=True, dollar_agrees=True,
                  fresh_sequence_after_stop=True, g10_ok=True)
        assert T.reentry_allowed(**ok) == (True, 0.5, [])
        ok2, size, why = T.reentry_allowed(**{**ok, "reentries_used": 1, "g10_ok": False})
        assert not ok2 and why == ["reentry_already_used", "g10_failed"]

    def test_pyramid(self):
        base = dict(beyond_tp1=True, fresh_same_direction_sequence=True, aggregate_risk=100.0, original_risk=100.0,
                    has_own_stop=True, fits_notional_budget=True, additions_so_far=0, into_retracement=True)
        assert T.pyramid_allowed(**base)[0]
        ok, why = T.pyramid_allowed(**{**base, "aggregate_risk": 120.0, "additions_so_far": 2, "into_retracement": False})
        assert not ok and why == ["aggregate_risk_exceeds_original", "max_two_additions", "extension_entry"]


class TestOwnerDecisions:
    def test_g1_cascade_kill_only_for_sign_flip(self):
        assert B.g1_cascade_kill("killed_rho_flip")
        assert not B.g1_cascade_kill("gate1_corr") and not B.g1_cascade_kill("ok")
