#!/bin/bash
# Resumable five-year real-bias funnel (counts only). Usage: bash scripts/funnel5y_resume.sh [OUTDIR] [PARALLEL]
# Skips every instrument/TF/venue whose final JSON exists. A job interrupted mid-run restarts from its first
# month (the cascade state is not serialisable); *.partial files are salvage records only, not resume points.
# OANDA jobs first, then ECN (sensitivity). Writes the report when all 28 JSONs exist.
OUT=${1:-../fun5y}; P=${2:-3}
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-/c/Users/nafim/work/venv/Scripts/python.exe}
mkdir -p "$OUT"
JOBS=""
for v in oanda ecn; do for c in EURUSD:M5 EURUSD:M15 GBPUSD:M5 GBPUSD:M15 USDJPY:M15 USDJPY:H1 USDCHF:M15 \
  AUDUSD:M15 USDCAD:M15 NZDUSD:M15 XAUUSD:M15 GBPJPY:M5 GBPJPY:M15 GBPJPY:H1; do
  i=${c%%:*}; t=${c##*:}; f="$OUT/${i}_${t}_${v}.json"
  [ -f "$f" ] || JOBS="$JOBS$i $t $v $f\n"
done; done
printf "$JOBS" | xargs -P "$P" -L 1 bash -c '"'"$PY"'" scripts/gate_funnel.py run $0 2021-12-15 2026-10-30 $2 real $3 --tf $1 > $3.log 2>&1'
n=$(ls "$OUT"/*.json 2>/dev/null | wc -l)
if [ "$n" -ge 28 ]; then "$PY" scripts/gate_funnel.py report "$OUT"/*.json > docs/gate-funnel-5y-real-bias.txt && echo "report written"; else echo "only $n/28 JSONs; rerun"; fi
