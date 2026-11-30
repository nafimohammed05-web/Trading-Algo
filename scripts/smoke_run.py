import sys, collections, time
sys.path.insert(0, '.')
from fx_engine.engine.dataprep import build_instrument_data
from fx_engine.engine.cascade import Cascade
inst, a, b = sys.argv[1], sys.argv[2], sys.argv[3]
t = time.time()
from fx_engine.engine import events as EV
ev = EV.load_events_csv('data/events/tier1_events.csv')
d = build_instrument_data('data/store', inst, a, b, events=ev)
c = Cascade(d); c.run(start=a, end=b)
print(inst, 'secs', round(time.time() - t))
print(collections.Counter((r['gate'], r['reason']) for r in c.rej.rows).most_common(12))
print(collections.Counter(e['type'] for e in c.events))
for tr in c.trades:
    print(tr.entry_time[:16], tr.direction, 'R', round(tr.realised_r, 2), tr.exit_reason, 'tier', tr.tier, 'env', tr.env, 'slip', round(tr.slippage, 6))
