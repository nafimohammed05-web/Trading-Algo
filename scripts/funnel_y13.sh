#!/bin/bash
# Years 1-3 ONLY (ends 2024-12-15, years 4-5 never loaded), OANDA, real bias, with per-calendar-year counts. Skips finished JSONs.
# Usage: bash scripts/funnel_y13.sh [OUTDIR] [PARALLEL]
OUT=${1:-../fun_y13}; P=${2:-3}
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-/c/Users/nafim/work/venv/Scripts/python.exe}; mkdir -p "$OUT"
J=""
for c in EURUSD:M5 GBPUSD:M5 GBPJPY:M5 EURUSD:M15 GBPUSD:M15 USDJPY:M15 USDJPY:H1 USDCHF:M15 AUDUSD:M15 USDCAD:M15 NZDUSD:M15 XAUUSD:M15 GBPJPY:M15 GBPJPY:H1; do
  i=${c%%:*}; t=${c##*:}; [ -f "$OUT/${i}_${t}_oanda.json" ] || J="$J$i $t\n"
done
printf "$J" | xargs -P "$P" -L 1 bash -c '"'"$PY"'" scripts/gate_funnel.py run $0 2021-12-15 2024-12-15 oanda real '"$OUT"'/$0_$1_oanda.json --tf $1 --split 2024-12-15 > '"$OUT"'/$0_$1_oanda.json.log 2>&1'
echo y13-complete
