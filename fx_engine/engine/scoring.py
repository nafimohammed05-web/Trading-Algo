"""Conviction scorecard (§11.1) and tier/environment consequences (§8, §9.3).  Pure functions.

Factor 9 (weekly profile) is pinned at 0 until §18.  Inputs are categorical so the caller (M3 cascade) decides
the classification; this module only maps them to points, clips, and applies the floors.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..config.params import EngineConfig

TIER_PTS = {"A": 20, "B": 13, "C": 7}
TEMPORAL_PTS = {"silver_bullet": 15, "macro": 12, "other": 7}
NESTING_PTS = {"h4_d1": 15, "h1": 9, "tf_s": 3}
DIVERGENCE_PTS = {"confirmed": 12, "absent": 6, "contradicted": -15}
ENV_PTS = {"LRLR": 12, "NEUTRAL": 0, "HRLR": -10}
PATH_PENALTY = -12


@dataclass(frozen=True)
class Score:
    total: int
    factors: dict
    floor: int
    passes: bool


def displacement_pts(atr_multiple: float) -> int:
    return 10 if atr_multiple >= 2.5 else 6 if atr_multiple >= 1.5 else 0


def target_pts(dol_tier: str, rr: float) -> int:
    if dol_tier == "A" and rr >= 3:
        return 10
    return 6 if rr >= 2 else 0


def bias_pts(abs_b: float) -> int:
    return 6 if abs_b >= 5 else 4 if abs_b >= 4 else 2 if abs_b >= 3 else 0


def cost_pts(c: float) -> int:
    return 6 if c <= 0.04 else 3 if c <= 0.07 else 0     # c > 0.10 never reaches scoring (G10)


def conviction_score(*, tier: str, temporal: str, nesting: str, divergence: str, env: str, disp_atr: float,
                     dol_tier: str, rr: float, abs_bias: float, cost_share: float, path_obstructed: bool,
                     cfg: EngineConfig | None = None) -> Score:
    cfg = cfg or EngineConfig()
    f = {
        "1_tier": TIER_PTS[tier], "2_temporal": TEMPORAL_PTS[temporal], "3_nesting": NESTING_PTS[nesting],
        "4_divergence": DIVERGENCE_PTS[divergence], "5_environment": ENV_PTS[env],
        "6_displacement": displacement_pts(disp_atr), "7_target": target_pts(dol_tier, rr),
        "8_bias": bias_pts(abs_bias), "9_weekly": 0, "10_cost": cost_pts(cost_share),
        "P_path": PATH_PENALTY if path_obstructed else 0,
    }
    total = max(0, min(100, sum(f.values())))
    floor = cfg.score_min_hrlr if env == "HRLR" else cfg.score_min
    return Score(total, f, floor, total >= floor)


def size_multiplier(tier: str, env: str) -> float:
    """Tier C 0.5x; HRLR halves again (§8, §9.2).  Silver-bullet/PM/re-engagement multipliers are applied by the caller."""
    m = 0.5 if tier == "C" else 1.0
    return m * (0.5 if env == "HRLR" else 1.0)


def runner_allowed(tier: str, env: str, score: int) -> bool:
    if env == "HRLR" or tier == "C":
        return False
    return True if tier == "A" else score >= 75
