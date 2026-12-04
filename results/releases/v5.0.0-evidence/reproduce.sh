#!/usr/bin/env bash
# BanglaTau v5.0.0 evidence reproduction — offline, $0.00 external spend.
#
# Verifies checksums, replays the oracle, and re-scores saved trajectories.
# Live model inference is NOT required and NOT invoked.
set -euo pipefail

EVIDENCE_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$EVIDENCE_DIR/../../.." && pwd)"
cd "$REPO_ROOT"

echo "==> [1/5] verify bundle checksums"
cd "$EVIDENCE_DIR"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum -c CHECKSUMS.sha256
else
  shasum -a 256 -c CHECKSUMS.sha256
fi
cd "$REPO_ROOT"

echo "==> [2/5] install pinned environment (offline wheels if cached)"
uv sync

echo "==> [3/5] verify frozen tasksets (hashes, counts, fingerprint)"
for v in v1.0 v3.0 v3.5 v4.0 v5.0; do
  uv run banglatau verify-taskset "$v"
done

echo "==> [4/5] replay the oracle (no model calls)"
uv run banglatau oracle --all

echo "==> [5/5] re-score saved trajectories offline"
uv run python scripts/analyze_failures.py --offline-rescore \
  --results results \
  --out-json results/audits/failure_taxonomy_v5.json \
  --out-md results/audits/failure_taxonomy_v5.md \
  --proposals results/audits/proposed_task_patches.md

echo "OK: evidence bundle verified and trajectories re-scored offline."
echo "Publishing (PyPI / Hugging Face / tags) remains gated by Issue #20."
