"""M4 plumbing check on the diagnostic window (default GBPJPY 2026-07).  COUNTS AND PASS/FAIL ONLY: no P&L is printed."""
import sys
import warnings
warnings.simplefilter("ignore")
sys.path.insert(0, ".")
import pandas as pd
from fx_engine.backtest import costmodel, null_model, reports, sensitivity
from fx_engine.engine import bias as BI, events as EV, targets as TG
from fx_engine.engine.cascade import Cascade
from fx_engine.engine.dataprep import build_instrument_data

inst, a, b = (sys.argv[1:4] + ["GBPJPY", "2026-07-01", "2026-08-01"][len(sys.argv) - 1:])[:3] if len(sys.argv) > 3 else ("GBPJPY", "2026-07-01", "2026-08-01")
ev = EV.load_events_csv("data/events/tier1_events.csv")
d = build_instrument_data("data/store", inst, a, b, events=ev)
tr = null_model.run_null_model(d.bars, d.atr_s, d.m1, inst, n=40, seed=11, stop_atr_mult=1.0)
rep = reports.performance_report(tr, include_expectancy=False)
viol = costmodel.check_no_mid_fills(tr, d.m1, max_slip_by_trade={t.entry_time: 0.15 * d.atr_s.max() for t in tr})
print(f"null model: {rep['n_trades']} trades, exits {rep['by_exit_reason']}, V1 no-mid-fill violations: {len(viol)}")
tr2 = null_model.run_null_model(d.bars, d.atr_s, d.m1, inst, n=40, seed=11, stop_atr_mult=1.0)
print("null model deterministic:", [(t.entry_time, t.realised_r) for t in tr] == [(t.entry_time, t.realised_r) for t in tr2])
c = Cascade(d)
real = c._stage1_real
def forced(i, t):
    real(i, t); s = c.sess
    s.bias = BI.BiasResult(BI.LONG, 4.0, {}); s.dxy_bias, s.killed = BI.USD_FLAT, False
    s.dol = TG.select_dol(float(d.bars["mid_close"].iloc[i]), "long", s.a_pools + c._swing_pools(i), float(d.atrh1_at[i]))
    return True
c._stage1_real = forced
c.run(start=a, end=b)
print("cascade (forced long, diagnostic):", reports.funnel_report(c.setup_log))
print("cost samples:", len(c.cost_samples))
for r in sensitivity.cost_pass_surface(c.cost_samples, [0.5, 1.0, 2.0], [0.0, 0.0105], c.cfg):
    print(f"  spread x{r['spread_mult']:<4} k_comm {r['k_commission']:<7} pass {r['passed']}/{r['n']}")
if c.trades:
    v = costmodel.check_no_mid_fills(c.trades, d.m1, max_slip_by_trade={t.entry_time: 0.15 * d.atr_s.max() for t in c.trades})
    print("strategy trades:", len(c.trades), "V1 violations:", len(v))
