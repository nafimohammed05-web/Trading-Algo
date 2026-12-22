"""Pool years 1-3 fills per arm per variant; each instrument counted once per arm at the arm's own timeframe. Counts only."""
import collections, json, os, sys
sys.path.insert(0, "scripts")
import gate_funnel as G
V = {"baseline": "../fun_y13", "S1": "../sens/S1", "S2": "../sens/S2", "S3": "../sens/S3"}
def load(d, i, t):
    return collections.Counter(json.load(open(f"{d}/{i}_{t}_oanda.json"))["by_period"]["y13"])
print("Per-combo years 1-3 funnel by variant (OANDA). armed / sweeps / confirmed / reach G10 / pass G10 / orders / fills")
tot = {}
for v, d in V.items():
    T = collections.Counter()
    for f in sorted(os.listdir(d)):
        if f.endswith("_oanda.json"):
            c = collections.Counter(json.load(open(f"{d}/{f}"))["by_period"]["y13"]); T.update(c)
    pas = T["order_placed"] + T["score_below_floor"]; reach = pas + T["g10_cost_gate_never_passed"]
    print(f"{v:9} all 14 combos pooled (NOT an arm rate): armed {T['armed_sessions']} sweeps {T['sweeps']} conf {T['confirmed']} reach {reach} pass {pas} orders {T['order_placed']} fills {T['filled']}")
print("\nArm projection (each instrument once, at the arm's timeframe). Fills = years 1-3 total; per year = /3; requirement 67/yr (200 total)")
print(f"{'arm':56}" + "".join(f"{v:>22}" for v in V))
for name, mem in G.ARMS.items():
    cells = []
    for v, d in V.items():
        cs = [load(d, i, t) for i, t in mem]
        f = sum(c["filled"] for c in cs); o = sum(c["order_placed"] for c in cs)
        pas = sum(c["order_placed"] + c["score_below_floor"] for c in cs); cf = sum(c["confirmed"] for c in cs)
        cells.append(f"conf{cf} pass{pas} ord{o} fill{f} ({f/3:.1f}/yr)")
    print(f"{name[:55]:56}" + "".join(f"{c:>22}" for c in cells))
