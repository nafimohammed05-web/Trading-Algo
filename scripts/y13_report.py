"""Per-year funnel, years 1-3 only, pooled over instrument/TF combos (OANDA, real bias). Counts only.
Usage: python scripts/y13_report.py DIR_WITH_JSONS BIAS_JSON_GLOB"""
import collections, glob, json, sys
import pandas as pd
d, g = sys.argv[1], sys.argv[2]
yr = collections.defaultdict(collections.Counter)
n = 0
for f in sorted(glob.glob(f"{d}/*_oanda.json")):
    j = json.load(open(f)); n += 1
    for y, c in j["by_period"].get("by_year13", {}).items():
        yr[y].update(c)
bc = pd.concat([pd.DataFrame(json.load(open(f))["rows"]) for f in glob.glob(g)])
bc = bc[bc["date"] < "2024-12-15"]; bc["y"] = bc["date"].str[:4]
sess = bc.groupby("y").size(); dirn = bc[bc["B"].abs() >= 3].groupby("y").size(); armed = bc[bc["stage1_ok"] & bc["has_dol"]].groupby("y").size()
print(f"Years 1-3 per-year funnel, pooled over {n} instrument/TF combos (OANDA, real bias). Session counts are instrument-sessions (9 instruments).")
print(f"{'year':6}{'inst-sessions':>14}{'|B|>=3':>8}{'armed':>7}{'sweeps':>8}{'confirmed':>10}{'g8 rr':>7}{'g9 stop':>8}{'reach G10':>10}{'pass G10':>9}{'score deaths':>13}{'orders':>7}{'fills':>6}")
for y in sorted(yr):
    c = yr[y]; pas = c["order_placed"] + c["score_below_floor"]; reach = pas + c["g10_cost_gate_never_passed"]
    print(f"{y:6}{int(sess.get(y,0)):>14}{int(dirn.get(y,0)):>8}{int(armed.get(y,0)):>7}{c['sweeps']:>8}{c['confirmed']:>10}{c['g8_rr_insufficient']:>7}{c['g9_stop_too_wide']:>8}{reach:>10}{pas:>9}{c['score_below_floor']:>13}{c['order_placed']:>7}{c['filled']:>6}")
