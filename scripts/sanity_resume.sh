#!/bin/bash
# Resume ALL outstanding diagnostic/funnel jobs; skips anything whose final JSON exists. Counts only, no P&L.
# Usage: bash scripts/sanity_resume.sh   (only when no gate_funnel/bias_coverage python process is running)
# 1) bias/coverage freeze pass (9 instruments, full window)   -> ../sanity/bc_<INST>.json
# 2) score-breakdown runs, years 1-3 only, 5 combos with G10 passes -> ../sanity/sc_<INST>_<TF>.json (+_score.json)
# 3) five-year ECN funnel (skips finished)                     -> ../fun5y/*_ecn.json, docs/gate-funnel-5y-real-bias.txt
# A job interrupted mid-run restarts from its first month (cascade state is not serialisable).
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-/c/Users/nafim/work/venv/Scripts/python.exe}; S=../sanity; mkdir -p $S
for i in EURUSD GBPUSD USDJPY USDCHF AUDUSD USDCAD NZDUSD XAUUSD GBPJPY; do
  [ -f $S/bc_$i.json ] || $PY scripts/bias_coverage.py $i 2021-12-15 2026-10-30 $S/bc_$i.json > $S/bc_$i.log 2>&1
done
J=""
for c in GBPUSD:M15 USDJPY:M15 GBPJPY:M15 GBPUSD:M5 GBPJPY:M5; do
  i=${c%%:*}; t=${c##*:}
  [ -f $S/sc_${i}_${t}_score.json ] || J="$J$i $t\n"
done
printf "$J" | xargs -P 2 -L 1 bash -c '"'"$PY"'" scripts/gate_funnel.py run $0 2021-12-15 2024-12-15 oanda real ../sanity/sc_$0_$1.json --tf $1 --score-log ../sanity/sc_$0_$1_score.json > ../sanity/sc_$0_$1.log 2>&1'
bash scripts/funnel5y_resume.sh ../fun5y 3
$PY scripts/bias_report.py $S/bc_[A-Z]*.json > docs/bias-gate-coverage-report.txt 2>&1
echo "resume complete"
