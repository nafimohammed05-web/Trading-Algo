"""Rule-based PROVISIONAL labels for setups_to_label.csv from the owner's trader-thesis criteria (2026-12-03).
Writes `label_provisional` + `label_basis`; never touches `human_verdict`. Criteria that need chart reading (5m BOS vs
HTF structure, unswept pool between entry and stop, named target) cannot be checked from the CSV, so 'valid' here
means 'passes every mechanical check', not 'a trader would take it'."""
import sys
import pandas as pd

p = sys.argv[1] if len(sys.argv) > 1 else "data/reference/setups/setups_to_label.csv"
d = pd.read_csv(p)


def label(r):
    if not bool(r.get("displacement_direction") == r.get("displacement_direction")) or r.get("displacement_direction") in (None, "", "none"):
        return "NO_SETUP", "no displacement after sweep"
    if not bool(r.inefficiency_found) or pd.isna(r.entry_array_type) or r.entry_array_type in ("", "none"):
        return "NO_SETUP", "no qualifying entry array (missing required stage)"
    if not bool(r.g7_pass):
        return "FALSE_TRIGGER", "entry on wrong side of equilibrium (chasing / not discount-premium)"
    if str(r.pool_tier) == "C":
        return "FALSE_TRIGGER", "sweep of a minor (Tier-C) level, not a true draw"
    if not bool(r.stop_ok):
        return "FALSE_TRIGGER", "stop wider than 1.0 x ATR(H1)"
    if isinstance(r.reject_reason, str) and r.reject_reason.strip():
        return "FALSE_TRIGGER", f"scanner reject: {r.reject_reason}"
    return "VALID", "named Tier-A/B sweep, displacement, array, correct half, stop ok (chart checks still needed)"


out = d.apply(lambda r: pd.Series(label(r), index=["label_provisional", "label_basis"]), axis=1)
for c in out.columns:
    d[c] = out[c]
d.to_csv(p, index=False)
print(d.label_provisional.value_counts().to_dict())
