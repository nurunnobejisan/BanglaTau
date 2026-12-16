#!/usr/bin/env bash
set -euo pipefail

# Reproducible local Ollama pilot benchmark for BanglaTau
# Usage: bash scripts/run_local_pilot.sh [LIMIT=1] [MAX_STEPS=20] [MODEL=ollama/qwen3.5:9b]

LIMIT="${1:-1}"
MAX_STEPS="${2:-20}"
MODEL="${3:-ollama/qwen3.5:9b}"
CONDITIONS=("C0" "C2")
DOMAINS=(
  agrifin bank civic_gov cross_domain edtech eticket fcommerce
  gov_services health_ed logistics mfs rideshare telecom telemed
  utility utility_bill weather_index_insurance
)

mkdir -p results/pilot_local

for cond in "${CONDITIONS[@]}"; do
  for dom in "${DOMAINS[@]}"; do
    out="results/pilot_local/${dom}_${cond}.json"
    echo "[pilot] Running ${MODEL} | domain=${dom} | cond=${cond} | limit=${LIMIT} | max_steps=${MAX_STEPS}"
    uv run banglatau run \
      --domain "${dom}" \
      --agent "${MODEL}" \
      --user "${MODEL}" \
      --condition "${cond}" \
      --trials 1 \
      --limit "${LIMIT}" \
      --max-steps "${MAX_STEPS}" \
      --out "${out}"
  done
done

uv run banglatau leaderboard build
