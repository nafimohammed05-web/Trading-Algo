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
            legs[leg] = Cascade(build_instrument_data("data/store", leg, a.start, a.end, events=ev))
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

    def _ns(*a_, **k_):
        nsess[0] += 1
        return ons(*a_, **k_)
    c._new_session = _ns
    c.run(start=a.start, end=a.end)

    rows = pd.DataFrame(c.rej.rows)
    if len(rows):
        rows["t"] = pd.to_datetime(rows["bar_time"], utc=True, format="mixed")
    tr = pd.DataFrame(c.transitions)
    tr["t"] = pd.to_datetime(tr["bar_time"], utc=True, format="mixed")
    out = collections.Counter()
    out["sweeps"] = int((tr["to_state"] == "SWEPT").sum())
    conf = tr.index[tr["to_state"] == "CONFIRMED"].tolist()
    out["confirmed"] = len(conf)
    out["sessions"] = nsess[0]
    out["armed_sessions"] = int((tr["trigger"] == "frozen_bias_ok").sum())
    out["filled"] = len(c.trades)
    for k in conf:
        t0 = tr.loc[k, "t"]
        nxt = tr.iloc[k + 1:]
        nxt = nxt[nxt["from_state"] == "CONFIRMED"]
        if nxt.empty:
            out["open_at_end"] += 1
            continue
        x = nxt.iloc[0]
        r = rows[(rows["t"] >= t0) & (rows["t"] <= x["t"])] if len(rows) else rows
        reasons = set(r["reason"]) if len(r) else set()
        if x["to_state"] == "PENDING":
            out["order_placed"] += 1
        elif x["trigger"] == "rr_insufficient":
            out["g8_rr_insufficient"] += 1
        elif x["trigger"] == "stop_too_wide":
            out["g9_stop_too_wide"] += 1
        elif x["trigger"] == "score_below_floor":
            out["score_below_floor"] += 1
        elif x["trigger"] == "confirmed_lifetime_elapsed":
            if "cost_gate_deferred" in reasons:
                out["g10_cost_gate_never_passed"] += 1
            elif any("g7_chasing" in z for z in reasons):
                out["g7_no_valid_array"] += 1
            else:
                out["other"] += 1
        else:
            out["other"] += 1
    json.dump(dict(inst=a.inst, tf=d.tf_s, start=a.start, end=a.end, venue=a.venue, dir=a.dir, factor=round(factor, 4),
                   k_commission=cfg.k_commission, counts=dict(out),
                   filled=len(c.trades), sessions=nsess[0]),
              open(a.out, "w"))
    # COUNTS ONLY: no P&L / R is recorded or printed (pre-registration hygiene, spec 15.6)
    print(json.dumps(dict(out)))


def report(files: list[str]) -> None:
    agg: dict = {}
    meta = {}
    for f in files:
        j = json.load(open(f))
        key = (j["inst"], j.get("tf", "M5"), j["venue"])
        meta[key] = (j["start"], j["end"], j["factor"], j["k_commission"])
        agg.setdefault(key, collections.Counter()).update(j["counts"])
    print("Gate funnel (setups, directions summed; forced-bias diagnostic population; sensitivity, config defaults unchanged)")
    print(ECN_NOTE)
    hdr = ["sweeps", "confirmed", "g7_no_valid_array", "g8_rr_insufficient", "g9_stop_too_wide",
           "g10_cost_gate_never_passed", "score_below_floor", "order_placed", "other", "open_at_end"]
    print(f"{'inst':8}{'tf':4}{'venue':7}" + "".join(f"{h[:14]:>15}" for h in hdr) + f"{'reach G10':>11}{'pass G10':>10}{'pass %':>8}")
    for key, c in sorted(agg.items()):
        passed = c["order_placed"] + c["score_below_floor"]
        reach = passed + c["g10_cost_gate_never_passed"]
        pct = 100 * passed / reach if reach else float("nan")
        print(f"{key[0]:8}{key[1]:4}{key[2]:7}" + "".join(f"{c[h]:>15}" for h in hdr) + f"{reach:>11}{passed:>10}{pct:>7.1f}%")
    for key, m in meta.items():
        print(key, "window", m[0], "->", m[1], "spread scale", m[2], "k_commission", m[3])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("inst"); r.add_argument("start"); r.add_argument("end")
    r.add_argument("venue", choices=["oanda", "ecn"]); r.add_argument("dir", choices=["long", "short", "real"])
    r.add_argument("out")
    r.add_argument("--ecn-spread", type=float, default=None)     # override; default = ecn_assumptions()
    r.add_argument("--ecn-comm", type=float, default=None)
    r.add_argument("--tf", default=None, choices=[None, "M5", "M15", "H1"])      # sensitivity override of TF_s
    g = sub.add_parser("report")
    g.add_argument("files", nargs="+")
    a = p.parse_args()
    run(a) if a.cmd == "run" else report(a.files)
