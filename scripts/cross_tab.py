"""Cross-tab by instrument (years 1-3 only, OANDA): armed-session share vs funnel stages. Counts only."""
import json, glob, collections, sys
import pandas as pd
bc = {}
for f in glob.glob("../sanity/bc_[A-Z]*.json"):
    j = json.load(open(f)); bc[j["inst"]] = pd.DataFrame(j["rows"])
print("YEARS 1-3 (2021-12-15..2024-12-14), OANDA, real bias; armed = frozen_bias_ok (directional, permitted, dollar agrees, DOL exists)")
print(f"{'inst':7}{'tf':4}{'sessions':>9}{'|B|>=3':>8}{'armed':>7}{'armed%':>8}{'sweeps':>8}{'confirmed':>10}{'reach G10':>10}{'pass G10':>9}{'score ok':>9}{'orders':>7}{'fills':>6}")
for f in sorted(glob.glob("../fun5y/*_oanda.json")):
    j = json.load(open(f)); i, t = j["inst"], j["tf"]
    c = collections.Counter(j["by_period"]["y13"])
    d = bc[i]; d = d[d["date"] < "2024-12-15"]
    n = len(d); dirn = int((d["B"].abs() >= 3).sum())
    pas = c["order_placed"] + c["score_below_floor"]; reach = pas + c["g10_cost_gate_never_passed"]
    print(f"{i:7}{t:4}{n:>9}{dirn:>8}{c['armed_sessions']:>7}{100*c['armed_sessions']/max(n,1):>7.1f}%{c['sweeps']:>8}{c['confirmed']:>10}{reach:>10}{pas:>9}{c['order_placed']:>9}{c['order_placed']:>7}{c['filled']:>6}")
