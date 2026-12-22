"""Blind labelling gallery: candles only, no engine output (no pool/sweep/entry/stop lines, no tier/displacement text).
Each chart shows the whole session (17:00 NY previous day -> 17:00 NY session date) plus 36h of context before it,
with NY-time axis, 02:00 NY freeze and 17:00 NY rollover lines (objective clock facts). Captions carry only the
template's pre-filled fields (id, inst, tf, session, direction). Output (gitignored): data/reference/setups_blind/.
Usage: python scripts/make_blind_gallery.py"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fx_engine.data.store import read_verified

OUT = Path("data/reference/setups_blind"); (OUT / "charts").mkdir(parents=True, exist_ok=True)
rows = list(csv.DictReader(open("docs/labels_v1_template.csv", encoding="utf-8")))
cache = {}
html = ["<!doctype html><meta charset=utf-8><title>V1 labelling (blind)</title><style>body{font:14px system-ui;margin:20px}"
        "figure{margin:0 0 28px}img{max-width:100%}</style><h1>V1 labelling (blind)</h1>"
        "<p>Candles only, New York time. Vertical lines: 02:00 NY (bias freeze), 17:00 NY (rollover). "
        "Fill <code>docs/labels_v1_template.csv</code> (keep 20 rows) and save as <code>data/reference/setups/labels_v1.csv</code>.</p>"]
for r in rows:
    key = (r["inst"], r["tf"])
    if key not in cache:
        cache[key] = read_verified(Path("data/store") / r["inst"] / r["tf"] / "bars.parquet")
    b = cache[key]
    s_end = pd.Timestamp(r["session"]).tz_localize("America/New_York") + pd.Timedelta(hours=17)
    s_start, c_start = s_end - pd.Timedelta(hours=24), s_end - pd.Timedelta(hours=60)
    idx_ny = b.index.tz_convert("America/New_York")
    d = b[(idx_ny >= c_start) & (idx_ny < s_end)]
    ny = d.index.tz_convert("America/New_York")
    fig, ax = plt.subplots(figsize=(13, 5), dpi=90)
    for k, (t, x) in enumerate(d.iterrows()):
        col = "#2a9d8f" if x.mid_close >= x.mid_open else "#d1495b"
        ax.vlines(k, x.mid_low, x.mid_high, color=col, lw=0.7)
        ax.add_patch(plt.Rectangle((k - 0.35, min(x.mid_open, x.mid_close)), 0.7, max(abs(x.mid_close - x.mid_open), 1e-9), color=col))
    marks = [k for k in range(1, len(ny)) if ny[k].hour == 2 and ny[k].minute == 0 and ny[k - 1].hour != 2 or
             (ny[k].hour == 17 and ny[k].minute == 0 and ny[k - 1].hour != 17)]
    for k in marks:
        ax.axvline(k, color="#999", lw=0.6, ls="--")
    step = max(1, len(ny) // 24)
    ax.set_xticks(range(0, len(ny), step))
    ax.set_xticklabels([ny[k].strftime("%d %H:%M") for k in range(0, len(ny), step)], rotation=60, fontsize=7)
    ax.set_xlim(-1, len(d)); ax.tick_params(axis="y", labelsize=7)
    ax.set_title(f"{r['id']}  {r['inst']} {r['tf']}  session {r['session']}  direction {r['direction']}", fontsize=10)
    fig.tight_layout(); fig.savefig(OUT / "charts" / f"{r['id']}.png"); plt.close(fig)
    html.append(f"<figure><img src='charts/{r['id']}.png'><figcaption><b>{r['id']}</b> {r['inst']} {r['tf']} | session {r['session']} | {r['direction']}</figcaption></figure>")
(OUT / "gallery_blind.html").write_text("\n".join(html), encoding="utf-8")
print("wrote", OUT / "gallery_blind.html", len(rows), "charts")
