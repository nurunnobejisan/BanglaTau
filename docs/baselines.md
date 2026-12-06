# Budget-Guarded Baseline Matrix (Issue #33)

This guide explains how to run reproducible `C0`–`C3` baseline evaluations using
`scripts/run_baseline_matrix.py` without exceeding your spend cap.

## 1. Plan first (zero API calls)

Always inspect the episode matrix (`192 × 4 = 768` episodes per trial) before
running live models:

```bash
uv run python scripts/run_baseline_matrix.py --agent ollama/qwen2.5:7b
```

Without `--execute`, the script prints the plan (`tasks_per_condition`,
`total_episodes`, `budget_usd`, `out_dir`) and exits cleanly without calling any
model.

## 2. Local Ollama baseline (free, offline)

BanglaTau enforces `BANGLATAU_OLLAMA_NUM_CTX >= 16384` and records model digest
provenance automatically:

```bash
BANGLATAU_OLLAMA_NUM_CTX=16384 uv run python scripts/run_baseline_matrix.py \
  --agent ollama/qwen2.5:7b \
  --user ollama/qwen2.5:7b \
  --trials 1 \
  --execute
```

## 3. Low-cost hosted LiteLLM baseline (budget-guarded)

Install the LiteLLM extra once, set your provider key in `.env` (never commit
`.env`), and cap spend with `BANGLATAU_BUDGET_USD` or `--budget-usd`:

```bash
uv sync --python 3.12 --extra dev --extra litellm
BANGLATAU_BUDGET_USD=2.50 uv run python scripts/run_baseline_matrix.py \
  --agent openai/gpt-4o-mini \
  --user openai/gpt-4o-mini \
  --trials 1 \
  --cache-dir .banglatau_cache \
  --execute
```

If a run stops on budget or daily quota, re-run the exact command with the same
`--out-dir` and `--cache-dir`: completed domain × condition cells are skipped
and cached LLM responses are reused.

## 4. Score, compare, and build the leaderboard

```bash
uv run banglatau compare results/baselines/<run_dir>
uv run banglatau export-summary results/baselines/<run_dir>
uv run banglatau leaderboard build
```

Note: Only `results/*.json` at the top level of `results/` (or explicitly
submitted via PR/issue) with `dry_run: false` and valid `v1.0` manifest hashes
appear on `results/LEADERBOARD.md` and `leaderboard/site/index.html`.
