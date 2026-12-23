"""Separate score check (owner request 2026-12-23): recompute each logged Stage-6 score from the WRITTEN scorecard
(spec 11.1, as pasted in docs/spec-excerpts-v2.0.md) with code that does not import fx_engine.engine.scoring, and
compare with the engine factor by factor.  Reads existing score logs only (gate_funnel.py --score-log); no engine run.

Inputs taken from the engine log as-is (cannot be recomputed without re-running detection): tier, nesting class,
divergence class, environment class, displacement size in ATR, DOL tier, R:R, |B|, cost share, path-obstruction flag.
Recomputed independently: the window class (from the bar time), every factor's points, the total and the floor.

  python scripts/score_check.py ../sanity/sc_*_score.json
Prints mismatches only (plus a one-line summary)."""
import json
import sys

import pandas as pd

NY = "America/New_York"


def mins(h):
    a, b = h.split(":")
    return int(a) * 60 + int(b)


def window_class(bar_close_utc):
    """Spec 7.2 at the bar's last minute: Silver Bullet 15, Macro / PM Silver Bullet 12, other approved window 7."""
    t = (pd.Timestamp(bar_close_utc) - pd.Timedelta(minutes=1)).tz_convert(NY)
    m = t.hour * 60 + t.minute
    inside = lambda a, b: mins(a) <= m < mins(b)  # noqa: E731
    if inside("03:00", "04:00") or inside("08:00", "09:00"):
        return "silver_bullet"
    if inside("09:50", "10:10") or inside("10:50", "11:10") or inside("14:00", "15:00"):
        return "macro"
    return "other"


def written_points(r):
    """Spec 11.1 table, read literally.  None = the written table gives no value for this input."""
    p = {}
    p["1_tier"] = {"A": 20, "B": 13, "C": 7}[r["tier"]]
    p["2_temporal"] = {"silver_bullet": 15, "macro": 12, "other": 7}[window_class(r["bar_time"])]
    p["3_nesting"] = {"h4_d1": 15, "h1": 9, "tf_s": 3}[r["nesting"]]
    p["4_divergence"] = {"confirmed": 12, "absent": 6, "contradicted": -15}[r["divergence"]]
    p["5_environment"] = {"LRLR": 12, "NEUTRAL": 0, "HRLR": -10}[r["env"]]
    d = r["disp_atr"]
    p["6_displacement"] = 10 if d >= 2.5 else 6 if d >= 1.5 else None
    rr = r["rr"]
    if r["dol_tier"] == "A" and rr >= 3:
        p["7_target"] = 10
    elif 2 <= rr < 3:
        p["7_target"] = 6
    else:
        p["7_target"] = None          # written table: "Tier-A DOL & RR>=3 / RR 2-3"; silent on non-A DOL with RR>=3
    b = r["abs_bias"]
    p["8_bias"] = 6 if b >= 5 else 4 if b >= 4 else 2 if b >= 3 else None
    p["9_weekly"] = 0
    c = r["cost_share"]
    p["10_cost"] = 6 if c <= 0.04 else 3 if c <= 0.07 else 0 if c <= 0.10 else None
    p["P_path"] = -12 if r["path_obstructed"] else 0
    floor = 80 if r["env"] == "HRLR" else 60
    return p, floor


def main(paths):
    recs = []
    for f in paths:
        recs += json.load(open(f))
    n_mis = 0
    for r in recs:
        p, floor = written_points(r)
        tag = f"{r['inst']} {r['tf']} {r['bar_time']}"
        out = []
        if window_class(r["bar_time"]) != r["temporal"]:
            out.append(f"window class: written {window_class(r['bar_time'])} vs engine {r['temporal']}")
        for k, v in p.items():
            e = r["factors"].get(k)
            if v is None:
                out.append(f"{k}: written table gives no value (DOL tier {r["dol_tier"]}, RR {r["rr"]:.3f}); engine {e}")
            elif v != e:
                out.append(f"{k}: written {v} vs engine {e}")
        tot = sum(v for v in p.values() if v is not None)
        if None not in p.values() and tot != r["total"]:
            out.append(f"total: written {tot} vs engine {r['total']}")
        if floor != r["floor"]:
            out.append(f"floor: written {floor} vs engine {r['floor']}")
        if None not in p.values() and (tot >= floor) != r["passes"]:
            out.append(f"pass/fail: written {tot >= floor} vs engine {r['passes']}")
        if out:
            n_mis += 1
            print(tag)
            for o in out:
                print("   ", o)
    print(f"{len(recs)} score records checked; {n_mis} with a mismatch or a gap in the written table")


if __name__ == "__main__":
    main(sys.argv[1:])
