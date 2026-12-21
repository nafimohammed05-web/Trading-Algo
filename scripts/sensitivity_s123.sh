#!/bin/bash
# Pre-registered sensitivities S1-S3 (docs/sensitivity-prereg-2026-12-15.md). Years 1-3 ONLY (end 2024-12-15), OANDA, real bias.
# Counts only. Skips finished JSONs. GBPJPY M5 (memory heavy) runs LAST, one at a time. Usage: bash scripts/sensitivity_s123.sh [OUTROOT] [PARALLEL]
ROOT=${1:-../sens}; P=${2:-3}
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-/c/Users/nafim/work/venv/Scripts/python.exe}
declare -A CFG=( [S1]="--cfg dxy_agree_mode=permissive" [S2]="--cfg bias_threshold=2" [S3]="--cfg dxy_agree_mode=permissive --cfg bias_threshold=2" )
run() { # id inst tf
  local o="$ROOT/$1/${2}_${3}_oanda.json"; mkdir -p "$ROOT/$1"
  [ -f "$o" ] || $PY scripts/gate_funnel.py run $2 2021-12-15 2024-12-15 oanda real "$o" --tf $3 --split 2024-12-15 ${CFG[$1]} > "$o.log" 2>&1
}
export -f run; export PY ROOT; export CFGS_S1="${CFG[S1]}" CFGS_S2="${CFG[S2]}" CFGS_S3="${CFG[S3]}"
JOBS=""
for s in S1 S2 S3; do for c in EURUSD:M5 GBPUSD:M5 EURUSD:M15 GBPUSD:M15 USDJPY:M15 USDJPY:H1 USDCHF:M15 AUDUSD:M15 USDCAD:M15 NZDUSD:M15 XAUUSD:M15 GBPJPY:M15 GBPJPY:H1; do
  JOBS="$JOBS$s ${c%%:*} ${c##*:}\n"; done; done
printf "$JOBS" | xargs -P "$P" -L 1 bash -c '
  declare -A CFG=( [S1]="$CFGS_S1" [S2]="$CFGS_S2" [S3]="$CFGS_S3" )
  o="$ROOT/$0/${1}_${2}_oanda.json"; mkdir -p "$ROOT/$0"
  [ -f "$o" ] || $PY scripts/gate_funnel.py run $1 2021-12-15 2024-12-15 oanda real "$o" --tf $2 --split 2024-12-15 ${CFG[$0]} > "$o.log" 2>&1'
for s in S1 S2 S3; do run $s GBPJPY M5; done
echo sensitivities-complete
