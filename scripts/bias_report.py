"""Summarise bias_coverage.py outputs: share of sessions with |B|>=3 per year/instrument, component defaults, DXY wiring.
Counts only. Usage: python scripts/bias_report.py ../sanity/bc_*.json"""
import collections
import json
import sys

import pandas as pd

rows, cov = [], {}
for f in sys.argv[1:]:
    j = json.load(open(f))
    cov[j["inst"]] = j["coverage"]
    rows += j["rows"]
df = pd.DataFrame(rows)
df["year"] = df["date"].str[:4]
df["absB"] = df["B"].abs()
df["dir"] = df["absB"] >= 3
df["ok"] = df["stage1_ok"]
for k in ("B1", "B2", "B3", "B4", "B5"):
    df[k] = df["parts"].apply(lambda p, k=k: None if not p else p.get(k))
print("Share of sessions with |B|>=3 (directional), per year x instrument; (n sessions)")
print((df.pivot_table(index="inst", columns="year", values="dir", aggfunc="mean") * 100).round(1).to_string())
print("\nAll-instrument pooled per year:", (df.groupby("year")["dir"].mean() * 100).round(1).to_dict(), "n", df.groupby("year").size().to_dict())
print("\n|B| distribution (pooled, all years):", df["absB"].value_counts(normalize=True).sort_index().round(3).to_dict())
print("\nDirectional AND passes G1/G2 (stage1_ok incl. dollar agree + DOL), % of sessions per year x inst")
print((df.pivot_table(index="inst", columns="year", values="ok", aggfunc="mean") * 100).round(1).to_string())
print("\nComponent zero-share % per year (pooled over instruments): B1..B5")
for k in ("B1", "B2", "B3", "B4", "B5"):
    print(k, (df.assign(z=(df[k] == 0)).groupby("year")["z"].mean() * 100).round(1).to_dict(), "missing(None):", int(df[k].isna().sum()))
print("\nB4 status counts:", collections.Counter(tuple(x) for x in df["b4"].dropna().apply(lambda v: (v[1],))).most_common())
print("\nDollar bias per year (non-cross instruments): share by state")
nc = df[df["inst"] != "GBPJPY"]
print(pd.crosstab(nc["year"], nc["dxy_bias"], normalize="index").round(3).to_string())
print("\nSessions with empty/short history (parts missing):", int(df["parts"].isna().sum()) + int(df["parts"].apply(lambda p: p == {} if p is not None else False).sum()))
print("\nDXY coverage per instrument:")
for k, v in cov.items():
    print(k, v)
