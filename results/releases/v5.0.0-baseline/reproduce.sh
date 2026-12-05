#!/usr/bin/env bash
# BanglaTau v5.0.0 baseline — exact verification commands (offline by default).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# 1. Verify pinned taskset / scorer / manifest checksums.
uv run python scripts/build_baseline_release.py --verify-pins-only

# 2. Replay the deterministic oracle (no model calls).
uv run banglatau oracle --all

# 3. Re-score every saved raw trajectory offline (no model calls).
uv run banglatau rescore results/releases/v5.0.0-baseline/raw_trajectories

# 4. Rebuild the summary and leaderboard from the raw artifacts.
uv run python scripts/build_baseline_release.py \
  --runs-dir results/runs/baseline_v5 \
  --out-dir results/releases/v5.0.0-baseline

# 5. Reproduce ONE model run from scratch (set MODEL_ID / USER_ID first).
# BANGLATAU_BUDGET_USD=<cap> uv run banglatau run-suite \
#   --agent "$MODEL_ID" --user "$USER_ID" --trials 4 \
#   --domains mfs,fcommerce,bank,telecom --conditions C0,C1,C2,C3 \
#   --out-dir results/runs/baseline_v5/<tier> \
#   --trajectory-dir results/runs/baseline_v5/<tier>
