import sys, collections, time
sys.path.insert(0, '.')
from fx_engine.engine.dataprep import build_instrument_data
from fx_engine.engine.cascade import Cascade
inst, a, b = sys.argv[1], sys.argv[2], sys.argv[3]
t = time.time()
from fx_engine.engine import events as EV
ev = EV.load_events_csv('data/events/tier1_events.csv')
d = build_instrument_data('data/store', inst, a, b, events=ev)
from fx_engine.engine import bias as BI
legs = {}
for leg in BI.CROSS_PROXY.get(inst, ()):
    legs[leg] = Cascade(build_instrument_data('data/store', leg, a, b, events=ev))
c = Cascade(d, proxy_legs=legs); c.run(start=a, end=b)
import pandas as pd
print('bias sessions', collections.Counter(str(x.get('trigger')) for x in c.transitions if x.get('to') in ('ARMED','DORMANT')).most_common(6)) if False else None
print(inst, 'secs', round(time.time() - t))
print(collections.Counter((r['gate'], r['reason']) for r in c.rej.rows).most_common(12))
print(collections.Counter(e['type'] for e in c.events))
for tr in c.trades:
    print(tr.entry_time[:16], tr.direction, 'R', round(tr.realised_r, 2), tr.exit_reason, 'tier', tr.tier, 'env', tr.env, 'slip', round(tr.slippage, 6))
