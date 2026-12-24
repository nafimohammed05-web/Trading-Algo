"""Strategy v3 draft: sessions in years 1-3 blocked by the 90-minute double-event rule for GBPJPY (v3 news list).

Calendar only: no market data, no setups, no outcomes. Uses fx_engine.engine.events.escalation_session_blocked
(v2.0 rule, gap <= 90 min inclusive) on data/events/events_v3.csv filtered to the owner's v3 GBPJPY list.
Years 1-3 = sessions 2021-11-01 .. 2024-12-14 (the v2.0 split, 2024-12-15).
"""
import datetime as dt
from collections import Counter
import pandas as pd
from fx_engine.engine import events as EV
from fx_engine.data.timeutil import session_end_date

V3_LIST = {("GBP", "BoE"), ("GBP", "CPI"), ("GBP", "Labour market"), ("JPY", "BoJ"), ("JPY", "CPI"),
           ("USD", "CPI"), ("USD", "NFP"), ("USD", "FOMC"), ("USD", "ISM Manufacturing"), ("USD", "Advance GDP")}
LO, HI = dt.date(2021, 11, 1), dt.date(2024, 12, 14)

ev = [e for e in EV.load_events_csv("data/events/events_v3.csv") if (e.currency, e.name) in V3_LIST]
ev.sort(key=lambda e: e.ts_utc)
sess = lambda t: pd.Timestamp(session_end_date(pd.DatetimeIndex([t]))[0]).date()
y13 = [e for e in ev if LO <= sess(e.ts_utc) <= HI]
print(f"v3 GBPJPY events in years 1-3: {len(y13)}  ({dict(Counter(f'{e.currency} {e.name}' for e in y13))})")
days = {sess(e.ts_utc) for e in y13}
print(f"sessions with at least one event: {len(days)}")
blocked = sorted(pd.Timestamp(d).date() for d in EV.escalation_session_blocked(ev) if LO <= pd.Timestamp(d).date() <= HI)
print(f"\nsessions blocked by the double-event rule (gap <= 90 min, v2.0 code): {len(blocked)}")
pairs = []
for a, b in zip(ev, ev[1:]):
    g = (b.ts_utc - a.ts_utc).total_seconds() / 60
    if g <= 90 and LO <= sess(a.ts_utc) <= HI:
        pairs.append((a, b, g))
print("by pair type:", dict(Counter(f"{a.currency} {a.name} + {b.currency} {b.name} ({int(g)} min)" for a, b, g in pairs)))
print(f"of which exactly 90 min apart: {sum(1 for *_, g in pairs if g == 90)} (blocked only because the rule is inclusive)")
for a, b, g in pairs:
    ny = a.ts_utc.tz_convert('America/New_York')
    print(f"  {sess(a.ts_utc)}  {ny:%H:%M} NY {a.currency} {a.name} + {b.ts_utc.tz_convert('America/New_York'):%H:%M} {b.currency} {b.name}  gap {int(g)} min")
v2 = [e for e in EV.pair_events("GBPJPY", EV.load_events_csv("data/events/tier1_events.csv"))]
print(f"\nfor comparison, v2.0 file + v2.0 GBPJPY filter (GBP/JPY only): {len([d for d in EV.escalation_session_blocked(v2) if LO <= pd.Timestamp(d).date() <= HI])} sessions")
