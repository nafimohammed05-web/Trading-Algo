"""Gate funnel (standard M5 output): how many setups survive each gate, split by venue.

  python scripts/gate_funnel.py run INST START END VENUE DIR OUT.json [--ecn-spread P] [--ecn-comm P]
  python scripts/gate_funnel.py report OUT1.json OUT2.json ...

VENUE: oanda  = quoted OANDA spreads from the store, k_commission 0 (default config).
       ecn    = SENSITIVITY ONLY: quotes (spread and s_norm) scaled so the median spread equals --ecn-spread (price
                units), plus k_commission = --ecn-comm.  The numbers are ASSUMPTIONS until the owner confirms the venue;
                nothing is written to the config defaults.
DIR:   long | short = bias forced to that direction on every session (bias-independent setup population; run both and
       report sums them) | real = the real bias engine.
Forced bias is DIAGNOSTIC ONLY (it bypasses G2); every other gate runs as configured.
"""
from __future__ import annotations

import argparse
import os
import time
import collections
import dataclasses
import json
import sys
import warnings

sys.path.insert(0, ".")
warnings.simplefilter("ignore")

import pandas as pd

OUTCOMES = ["g7_no_valid_array", "g8_rr_insufficient", "g9_stop_too_wide", "g10_cost_gate_never_passed",
            "score_below_floor", "order_placed", "other", "open_at_end"]


ECN_NOTE = ("ECN assumptions (NOT confirmed, replace when a broker is chosen): GBPJPY spread 1.0 pip (0.010 yen) + "
            "commission 0.0105 yen round turn; every other instrument spread = 0.30 x OANDA median quote, commission = "
            "$7 per 100k units round turn converted to quote-currency price units (XAUUSD $7 per 100 oz = 0.07).")


def ecn_assumptions(inst: str, price: float, oanda_median: float) -> tuple[float, float]:
    """(median ECN spread, round-turn commission) in price units."""
    if inst == "GBPJPY":
        return 0.010, 0.0105
    spread = 0.30 * oanda_median
    if inst == "XAUUSD":
        return spread, 0.07
    usd_base = inst in ("USDJPY", "USDCHF", "USDCAD")
    return spread, 0.00007 * (price if usd_base else 1.0)


def run(a) -> None:
    from fx_engine.config.params import EngineConfig
    from fx_engine.engine import bias as BI, events as EV, targets as TG
    from fx_engine.engine.cascade import Cascade
    from fx_engine.engine.dataprep import build_instrument_data

    ev = EV.load_events_csv("data/events/tier1_events.csv")
    cfg = EngineConfig()
    if a.cfg:                                         # pre-registered sensitivity overrides only; defaults untouched when absent
        kv = {}
        for item in a.cfg:
            k, v = item.split("=", 1)
            cur = getattr(cfg, k)
            kv[k] = type(cur)(v) if not isinstance(cur, bool) else v.lower() in ("1", "true")
        cfg = dataclasses.replace(cfg, **kv)         # re-runs the [G]/[E] validation: a [G] violation raises
        print("CFG OVERRIDES:", kv, "config_hash", cfg.config_hash(), flush=True)
    base_cfg = cfg
    d = build_instrument_data("data/store", a.inst, a.start, a.end, events=ev, tf_s=a.tf)
    factor = 1.0
    if a.venue == "ecn":
        med = float(d.m1_spread.median()) if len(d.m1_spread) else float("nan")
        spread_t, comm = ecn_assumptions(a.inst, float(d.bars["mid_close"].median()), med)
        if a.ecn_spread is not None:
            spread_t = a.ecn_spread
        if a.ecn_comm is not None:
            comm = a.ecn_comm
        factor = spread_t / med
        cfg = dataclasses.replace(cfg, k_commission=comm)
    legs = {}
    if a.dir == "real":
        for leg in BI.CROSS_PROXY.get(a.inst, ()):
            legs[leg] = Cascade(build_instrument_data("data/store", leg, a.start, a.end, events=ev), cfg=base_cfg)
    c = Cascade(d, cfg=cfg, proxy_legs=legs)
    if factor != 1.0:
        oq = c._quote

        def q(t):
            sp, sn = oq(t)
            return sp * factor, sn * factor
        c._quote = q
    if a.dir in ("long", "short"):
        o1 = c._stage1_real

        def s1(i, t):
            o1(i, t)
            s = c.sess
            s.bias = BI.BiasResult(BI.LONG if a.dir == "long" else BI.SHORT, 4.0 if a.dir == "long" else -4.0,
                                   s.bias.parts if s.bias is not None else {})
            price = float(c.d.bars["mid_close"].iloc[i])
            s.dol = TG.select_dol(price, a.dir, s.a_pools + c._swing_pools(i), float(c.d.atrh1_at[i]))
            s.dxy_bias, s.killed = BI.USD_FLAT, False
            return True
        c._stage1_real = s1
    nsess = [0]
    ons = c._new_session
    last_month = [None]
    t_wall = time.time()
    split = pd.Timestamp(a.split, tz="UTC")

    def _ns(sd, t, *a_, **k_):
        nsess[0] += 1
        ym = (pd.Timestamp(sd).year, pd.Timestamp(sd).month)
        if ym != last_month[0]:
            if last_month[0] is not None and ym[1] in (1, 7):
                _write(partial=True)
            print(f"[{a.inst} {d.tf_s} {a.venue}] {ym[0]}-{ym[1]:02d} sessions={nsess[0]} "
                  f"trades={len(c.trades)} elapsed={time.time() - t_wall:.0f}s", flush=True)
            last_month[0] = ym
        return ons(sd, t, *a_, **k_)
    c._new_session = _ns

    class _Multi:
        def __init__(self, cs): self.cs = cs
        def __getitem__(self, k): return self.cs[0][k]
        def __setitem__(self, k, v):
            dlt = v - self.cs[0][k]
            for c_ in self.cs:
                c_[k] += dlt

    def _summ():
        rows = pd.DataFrame(c.rej.rows)
        if len(rows):
            rows["t"] = pd.to_datetime(rows["bar_time"], utc=True, format="mixed")
        tr = pd.DataFrame(c.transitions)
        if not len(tr):
            return {}, {}
        tr["t"] = pd.to_datetime(tr["bar_time"], utc=True, format="mixed")
        per = {"y13": collections.Counter(), "y45": collections.Counter()}
        yr = collections.defaultdict(collections.Counter)      # calendar year, years 1-3 only (y4-5 stays totals)

        def B(t):
            if t < split:
                return _Multi([per["y13"], yr[str(t.year)]])
            return per["y45"]
        for k_, g_ in (("sessions", None),):
            pass
        conf = tr.index[tr["to_state"] == "CONFIRMED"].tolist()
        for i in tr.index[tr["to_state"] == "SWEPT"]:
            B(tr.loc[i, "t"])["sweeps"] += 1
        for i in tr.index[tr["trigger"] == "frozen_bias_ok"]:
            B(tr.loc[i, "t"])["armed_sessions"] += 1
        for k in conf:
            t0 = tr.loc[k, "t"]
            o = B(t0)
            o["confirmed"] += 1
            nxt = tr.iloc[k + 1:]
            nxt = nxt[nxt["from_state"] == "CONFIRMED"]
            if nxt.empty:
                o["open_at_end"] += 1
                continue
            x = nxt.iloc[0]
            r = rows[(rows["t"] >= t0) & (rows["t"] <= x["t"])] if len(rows) else rows
            reasons = set(r["reason"]) if len(r) else set()
            if x["to_state"] == "PENDING":
                o["order_placed"] += 1
            elif x["trigger"] == "rr_insufficient":
                o["g8_rr_insufficient"] += 1
            elif x["trigger"] == "stop_too_wide":
                o["g9_stop_too_wide"] += 1
            elif x["trigger"] == "score_below_floor":
                o["score_below_floor"] += 1
            elif x["trigger"] == "confirmed_lifetime_elapsed":
                if "cost_gate_deferred" in reasons:
                    o["g10_cost_gate_never_passed"] += 1
                elif any("g7_chasing" in z for z in reasons):
                    o["g7_no_valid_array"] += 1
                else:
                    o["other"] += 1
            else:
                o["other"] += 1
        for t_ in c.trades:
            tt = pd.Timestamp(t_.entry_time)
            tt = tt.tz_convert("UTC") if tt.tzinfo else tt.tz_localize("UTC")
            B(tt)["filled"] += 1
        out_ = {k: dict(v) for k, v in per.items()}
        out_["by_year13"] = {k: dict(v) for k, v in yr.items()}
        return out_, {}

    def _write(partial=False):
        per, _ = _summ()
        tot = collections.Counter()
        for k_, v in per.items():
            if k_ in ("y13", "y45"):
                tot.update(v)
        tot["sessions"] = nsess[0]
        dest = a.out + (".partial" if partial else "")
        with open(dest + ".tmp", "w") as fh:          # atomic: a kill never leaves a half-written file
            json.dump(dict(inst=a.inst, tf=d.tf_s, start=a.start, end=a.end, venue=a.venue, dir=a.dir,
                           factor=round(factor, 4), k_commission=cfg.k_commission, split=a.split,
                           partial=partial, counts=dict(tot), by_period=per,
                           filled=len(c.trades), sessions=nsess[0]), fh)
        os.replace(dest + ".tmp", dest)
        if not partial and os.path.exists(a.out + ".partial"):
            os.remove(a.out + ".partial")
    score_log = []
    if a.score_log:
        from fx_engine.engine import scoring as SC
        import fx_engine.engine.cascade as CAS
        orig = CAS.SC.conviction_score

        def logged(**kw):
            res = orig(**kw)
            cs = c.cost_samples[-1] if c.cost_samples else {}
            score_log.append(dict(bar_time=cs.get("bar_time"), inst=a.inst, tf=d.tf_s, dir=a.dir,
                                  **{k: (v if isinstance(v, (int, float, str, bool)) else str(v)) for k, v in kw.items() if k != "cfg"},
                                  total=res.total, floor=res.floor, passes=bool(res.passes), factors=res.factors,
                                  G=dict(sess_B=float(c.sess.bias.B) if c.sess and c.sess.bias else None)))
            return res
        CAS.SC.conviction_score = logged
    c.run(start=a.start, end=a.end)
    if a.score_log:
        json.dump(score_log, open(a.score_log, "w"))
    _write(partial=False)
    # COUNTS ONLY: no P&L / R is recorded or printed (pre-registration hygiene, spec 15.6)
    print("done", a.inst, d.tf_s, a.venue, "filled", len(c.trades), flush=True)


ARMS = {
    "A1 (as written: M5 EURUSD/GBPUSD/GBPJPY, M15 others)": [
        ("EURUSD", "M5"), ("GBPUSD", "M5"), ("GBPJPY", "M5"), ("USDJPY", "M15"), ("USDCHF", "M15"),
        ("AUDUSD", "M15"), ("USDCAD", "M15"), ("NZDUSD", "M15"), ("XAUUSD", "M15")],
    "A2 (M15 for all)": [
        ("EURUSD", "M15"), ("GBPUSD", "M15"), ("GBPJPY", "M15"), ("USDJPY", "M15"), ("USDCHF", "M15"),
        ("AUDUSD", "M15"), ("USDCAD", "M15"), ("NZDUSD", "M15"), ("XAUUSD", "M15")],
    "C1 (XAUUSD M15 only)": [("XAUUSD", "M15")],
    "C2 (XAUUSD M15 + GBPJPY H1 + USDJPY H1)": [("XAUUSD", "M15"), ("GBPJPY", "H1"), ("USDJPY", "H1")],
    "C3 (XAUUSD M15 + GBPJPY M15/H1 + USDJPY M15/H1)": [
        ("XAUUSD", "M15"), ("GBPJPY", "M15"), ("GBPJPY", "H1"), ("USDJPY", "M15"), ("USDJPY", "H1")],
}
V2_MIN, V3_MIN, YEARS_13, YEARS_45 = 200, 150, 3.0, 2.0


def report(files: list[str]) -> None:
    agg: dict = {}
    meta = {}
    per13: dict = {}
    per45: dict = {}
    for f in files:
        j = json.load(open(f))
        key = (j["inst"], j.get("tf", "M5"), j["venue"])
        meta[key] = (j["start"], j["end"], j["factor"], j["k_commission"])
        agg.setdefault(key, collections.Counter()).update(j["counts"])
        bp = j.get("by_period")
        if bp:
            per13.setdefault(key, collections.Counter()).update(bp.get("y13", {}))
            per45.setdefault(key, collections.Counter()).update(bp.get("y45", {}))
    print("Gate funnel (REAL bias; counts only, no P&L; config defaults unchanged)")
    print(ECN_NOTE)
    hdr = ["sweeps", "confirmed", "g7_no_valid_array", "g8_rr_insufficient", "g9_stop_too_wide",
           "g10_cost_gate_never_passed", "score_below_floor", "order_placed", "other", "open_at_end"]

    def table(title, d):
        print("\n" + title)
        print(f"{'inst':8}{'tf':4}{'venue':7}" + "".join(f"{h[:14]:>15}" for h in hdr) + f"{'reach G10':>11}{'pass G10':>10}{'pass %':>8}{'filled':>8}")
        for key, c in sorted(d.items()):
            passed = c["order_placed"] + c["score_below_floor"]
            reach = passed + c["g10_cost_gate_never_passed"]
            pct = 100 * passed / reach if reach else float("nan")
            print(f"{key[0]:8}{key[1]:4}{key[2]:7}" + "".join(f"{c[h]:>15}" for h in hdr) + f"{reach:>11}{passed:>10}{pct:>7.1f}%{c['filled']:>8}")

    if per13:
        table("YEARS 1-3 (calibration window; decisions are made from this table only)", per13)
        print("\nYEARS 4-5 (held-out; totals only, no stage breakdown; not used for any decision)")
        print(f"{'inst':8}{'tf':4}{'venue':7}{'order_placed':>14}{'filled':>8}")
        for key, c in sorted(per45.items()):
            print(f"{key[0]:8}{key[1]:4}{key[2]:7}{c['order_placed']:>14}{c['filled']:>8}")
        print(f"\nV2 needs >= {V2_MIN} trades in years 1-3 ({V2_MIN / YEARS_13:.0f}/yr); V3 needs >= {V3_MIN} in years 4-5 ({V3_MIN / YEARS_45:.0f}/yr)."
              " Arms pool instruments; fills are in the real-bias cascade (bias, cost gate, score, G8, G9 all applied).")
        for venue in ("oanda", "ecn"):
            print(f"\nARM PROJECTION, venue={venue} (years 1-3 fills/yr; years 4-5 total fills vs requirement)")
            print(f"{'arm':58}{'y1-3 fills':>11}{'per yr':>8}{'x short of 67/yr':>18}{'y4-5 fills':>11}{'x short of 75/yr':>18}")
            for name, members in ARMS.items():
                ks = [(i, t, venue) for i, t in members]
                if not all(k in per13 for k in ks):
                    print(f"{name:58}  (incomplete: {[k[:2] for k in ks if k not in per13]})")
                    continue
                f13 = sum(per13[k]["filled"] for k in ks)
                f45 = sum(per45[k]["filled"] for k in ks)
                yr = f13 / YEARS_13
                s13 = f"{(V2_MIN / YEARS_13) / yr:.1f}x" if yr else "inf"
                s45 = f"{(V3_MIN / YEARS_45) / (f45 / YEARS_45):.1f}x" if f45 else "inf"
                print(f"{name:58}{f13:>11}{yr:>8.1f}{s13:>18}{f45:>11}{s45:>18}")
    else:
        table("FUNNEL (single window)", agg)
    for key, m in meta.items():
        print(key, "window", m[0], "->", m[1], "spread scale", m[2], "k_commission", m[3])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("inst"); r.add_argument("start"); r.add_argument("end")
    r.add_argument("venue", choices=["oanda", "ecn"]); r.add_argument("dir", choices=["long", "short", "real"])
    r.add_argument("out")
    r.add_argument("--cfg", action="append", default=None)       # pre-registered override, key=value (repeatable)
    r.add_argument("--score-log", default=None)      # diagnostic: dump every Stage-6 score evaluation (counts/factors only)
    r.add_argument("--split", default="2024-12-15")   # years 1-3 | years 4-5 boundary (5y window from 2021-12-15)
    r.add_argument("--ecn-spread", type=float, default=None)     # override; default = ecn_assumptions()
    r.add_argument("--ecn-comm", type=float, default=None)
    r.add_argument("--tf", default=None, choices=[None, "M5", "M15", "H1"])      # sensitivity override of TF_s
    g = sub.add_parser("report")
    g.add_argument("files", nargs="+")
    a = p.parse_args()
    run(a) if a.cmd == "run" else report(a.files)
