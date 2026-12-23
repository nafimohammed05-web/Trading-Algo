"""Fixed random labelling order for the V1 setups (owner decision 2026-12-23).

Uses ONLY the template's ids (no engine results): sort the ids, shuffle with random.Random(SEED), write
docs/labelling-order.csv.  The first 5 are the pilot.  Re-running gives the same order.

  python scripts/make_label_order.py"""
import csv
import random

SEED = 20261223
PILOT = 5

ids = sorted(r["id"] for r in csv.DictReader(open("docs/labels_v1_template.csv", encoding="utf-8")))
random.Random(SEED).shuffle(ids)
with open("docs/labelling-order.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["order", "id", "pilot"])
    for k, i in enumerate(ids, 1):
        w.writerow([k, i, "Y" if k <= PILOT else ""])
print(len(ids), "ids; seed", SEED, "; pilot:", ids[:PILOT])
