"""Build data/events/tier1_events.csv (v2.0, frozen) or, with --v3, data/events/events_v3.csv (v2.0 events + US/UK/JP CPI) (UTC) from the per-source decision-date files in data/events/dates/.

Sources (see data/events/SOURCES.md): FOMC federalreserve.gov, NFP bls.gov/schedule, ECB ecb.europa.eu calendar (via archived
snapshots for past years), BoE bankofengland.co.uk Summary-and-minutes pages, BoJ boj.or.jp MPM tables.
Release clocks (local): NFP 08:30 New York; FOMC statement 14:00 New York (decision = day 2); ECB 13:45 Frankfurt before 2022-07-21,
14:15 from 2022-07-21 (change dated between the 2022-06-09 and 2022-07-21 meetings from archived ECB pages); BoE 12:00 London
(no source page states it; kept from the owner's original file); BoJ 03:00 UTC (APPROXIMATION: the release time varies).
"""
import csv
import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

D = Path("data/events/dates")
NY, BE, LO = ZoneInfo("America/New_York"), ZoneInfo("Europe/Berlin"), ZoneInfo("Europe/London")
UTC = ZoneInfo("UTC")


def load(name):
    return [dt.date.fromisoformat(r["date"]) for r in csv.DictReader(open(D / name))]


def at(d, hh, mm, tz):
    return dt.datetime.combine(d, dt.time(hh, mm), tzinfo=tz).astimezone(UTC)


rows = []
for d in load("nfp.csv"):
    rows.append((at(d, 8, 30, NY), "USD", "NFP"))
for d in load("fomc.csv"):
    rows.append((at(d, 14, 0, NY), "USD", "FOMC"))
for d in load("ecb.csv"):
    rows.append((at(d, 13, 45, BE) if d < dt.date(2022, 7, 21) else at(d, 14, 15, BE), "EUR", "ECB"))
for d in load("boe.csv"):
    rows.append((at(d, 12, 0, LO), "GBP", "BoE"))
for d in load("boj.csv"):
    rows.append((dt.datetime.combine(d, dt.time(3, 0), tzinfo=UTC), "JPY", "BoJ"))
V3 = "--v3" in sys.argv
if V3:
    # Strategy v3 draft only (docs/strategy-v3.md). Never written into tier1_events.csv: v2.0 stays frozen.
    # Release clocks: US CPI 08:30 New York (bls.gov schedule pages print 08:30 AM ET); UK CPI 07:00 London
    # (ons.gov.uk release page "7:00am"); Japan national CPI 08:30 Tokyo (e-Stat release calendar).
    TK = ZoneInfo("Asia/Tokyo")
    for d in load("cpi_us.csv"):
        rows.append((at(d, 8, 30, NY), "USD", "CPI"))
    for d in load("cpi_uk.csv"):
        rows.append((at(d, 7, 0, LO), "GBP", "CPI"))
    for d in load("cpi_jp.csv"):
        rows.append((at(d, 8, 30, TK), "JPY", "CPI"))
    # Added 2026-12-24 (v3 GBPJPY list): UK labour market 07:00 London (ons.gov.uk release page "7:00am");
    # ISM Manufacturing 10:00 New York (ISM releases via PR Newswire, "10:00 ET"); US advance GDP 08:30 New York
    # (bea.gov release pages "EMBARGOED UNTIL RELEASE AT 8:30 a.m. EST/EDT"; 2025 Q3 = the 2025-12-23 initial estimate
    # that replaced the cancelled advance estimate).
    for d in load("uk_labour.csv"):
        rows.append((at(d, 7, 0, LO), "GBP", "Labour market"))
    for d in load("ism_mfg.csv"):
        rows.append((at(d, 10, 0, NY), "USD", "ISM Manufacturing"))
    for d in load("us_gdp_adv.csv"):
        rows.append((at(d, 8, 30, NY), "USD", "Advance GDP"))
rows.sort()
# weekday sanity per source
chk = {"NFP": {4, 3, 1, 2}, "FOMC": {1, 2, 3}, "ECB": {3}, "BoE": {3}}
bad = [(r[2], r[0].date()) for r in rows if r[2] in chk and r[0].astimezone(NY if r[2] in ("NFP", "FOMC") else UTC).weekday() not in chk[r[2]]]
print("weekday anomalies:", bad)
out = Path("data/events/events_v3.csv" if V3 else "data/events/tier1_events.csv")
if "--write" in sys.argv:
    with open(out, "w", newline="") as f:
        f.write("ts_utc,currency,name\n")
        for t, c, n in rows:
            f.write(f"{t:%Y-%m-%d %H:%M},{c},{n}\n")
    print("wrote", len(rows), "rows to", out)
elif not V3:
    old = {(l.split(",")[0], l.split(",")[2].strip()) for l in open(out).read().splitlines()[1:]}
    new = {(f"{t:%Y-%m-%d %H:%M}", n) for t, c, n in rows}
    o24 = {x for x in old if x[0].startswith("2024")}
    n24 = {x for x in new if x[0].startswith("2024")}
    print("2024 rows: existing", len(o24), "new", len(n24), "only in existing:", sorted(o24 - n24), "only in new:", sorted(n24 - o24))
