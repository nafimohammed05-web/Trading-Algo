"""V1 check: replay each labelled setup's session through the real cascade (bias forced to the labelled direction) and compare.

  python scripts/v1_check.py data/reference/setups/labels_v1.csv [--price-tol 0.0002]

Prints PASS/FAIL per label with the differing fields, then runs every session TWICE and reports whether the outputs are identical
(determinism).  Exit code 0 only if every label passes and both runs match.  A file with fewer than 20 labels is
reported as "PILOT, not a V1 pass" (exit 3).  final_state SCORE = passed every gate through G10 (accepts PENDING or a
score-floor rejection): V1 labels do not validate the score stage."""
import argparse
import collections
import sys
import warnings

warnings.simplefilter("ignore")
sys.path.insert(0, ".")
from fx_engine.backtest import v1_replay as V

ap = argparse.ArgumentParser()
ap.add_argument("labels")
ap.add_argument("--price-tol", type=float, default=0.0002, help="price tolerance in price units (default 2 pips on 4-decimal pairs; use 0.02 for JPY pairs)")
a = ap.parse_args()
try:
    labels = V.load_labels(a.labels)
except V.LabelFormatError as e:
    print("LABEL FILE ERROR (nothing was compared):", e)
    sys.exit(2)
groups = collections.defaultdict(list)
for l in labels:
    groups[(l["inst"], l["tf"] or None, l["session"], l["direction"])].append(l)
results, deterministic = [], True
for (inst, tf, session, direction), ls in groups.items():
    c1 = V.replay_session(inst, tf, session, direction)
    c2 = V.replay_session(inst, tf, session, direction)
    same = V.setups_hash(c1.setup_log) == V.setups_hash(c2.setup_log)
    tol = a.price_tol * (100 if inst.endswith("JPY") and a.price_tol < 0.01 else 1)
    for r in V.compare(ls, c1.setup_log, tol):
        print(("PASS " if r.ok else "FAIL ") + r.label_id, "" if r.ok else "; ".join(r.diffs))
        results.append(r)
    if not same:
        print(f"NONDETERMINISTIC {inst} {session} {direction}")
        deterministic = False
line, code = V.verdict(results, len(labels), deterministic)
print("Note: final_state SCORE accepts either score outcome; V1 labels do not validate the score stage.")
print(line)
sys.exit(code)
