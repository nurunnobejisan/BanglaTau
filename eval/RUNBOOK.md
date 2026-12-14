# BanglaTau Full Benchmark Runbook (`8–12 Models × C0–C3 × k=4`)

## 1. Environment Variables & Ollama Setup

Export the API keys for the providers you want to evaluate:

```bash
export OPENAI_API_KEY="sk-..."
export ANTHROPIC_API_KEY="sk-ant-..."
export GEMINI_API_KEY="AIza..."
export OPENROUTER_API_KEY="sk-or-..."
export OLLAMA_HOST="http://localhost:11434"
export BANGLATAU_BUDGET_USD="150.0"
```

If running local open-weights models via Ollama:

```bash
ollama pull qwen2.5:14b
ollama pull llama3.1:8b
```

## 2. Preflight Check (No API Spend)

Verify which models are `READY` vs `MISSING_CREDENTIALS` and inspect the estimated budget:

```bash
uv run python scripts/run_benchmark_matrix.py --preflight
```

## 3. Smoke Test (1 Task × 1 Trial)

Verify credentials and tool-calling end-to-end before launching the full matrix:

```bash
uv run banglatau run --domain mfs --agent openai/gpt-4o-mini --user openai/gpt-4o-mini \
  --condition banglish-user --trials 1 --max-tasks 1 --out results/smoke-mfs.json
```

## 4. Full Background Execution (`tmux` / `nohup`) & Live Monitor

```bash
# Start in tmux
tmux new -s banglatau-eval
uv run python scripts/run_benchmark_matrix.py --resume 2>&1 | tee results/matrix_run.log

# Or with nohup
nohup uv run python scripts/run_benchmark_matrix.py --resume > results/matrix_run.log 2>&1 &
```

Monitor live progress:

```bash
wc -l results/matrix_checkpoints.jsonl && tail -n 20 results/matrix_run.log
```

## 5. Aggregate Results

Compute `pass@1`, `pass@4`, `pass^4`, and `C0 → C3` deltas (incomplete cells remain `PENDING`):

```bash
uv run python scripts/run_benchmark_matrix.py --aggregate --out results/matrix_summary.json
```
