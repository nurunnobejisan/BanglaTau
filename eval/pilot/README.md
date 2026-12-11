# Pilot sample (`v1.0` core)

This directory contains a small, deterministic pilot sample used to exercise
the simulator, scorer, and logging pipeline before freezing `v1.1`. It is **not**
the launch matrix.

- `task_ids.json` — `{domain: [task_id, ...]}` input for
  `banglatau run-suite --task-ids-file`.
- `selection.json` — difficulty, script, and address form for each selected
  task.
- `runs/` — local pilot outputs (ignored by git until reviewed).
- `scripts/summarize_pilot.py` (repo root) prints a compact per-cell table
  from the run JSONs:

```bash
uv run python scripts/summarize_pilot.py eval/pilot/runs/qwen3.5_9b
```

Rebuild the sample:

```bash
uv run python scripts/build_pilot_sample.py --per-domain 4
```

Run the pilot with a local Ollama model:

```bash
uv run banglatau run-suite \
  --agent ollama/qwen3.5:9b \
  --user ollama/qwen3.5:9b \
  --conditions C0,C1,C2,C3 --trials 1 \
  --domains mfs,fcommerce,bank,telecom \
  --task-ids-file eval/pilot/task_ids.json \
  --max-steps 15 \
  --out-dir eval/pilot/runs/qwen3.5_9b
```

A pilot run is evidence for pipeline debugging only. It must not be merged into
the leaderboard or cited as a model ranking. Pilot results include
`simulator_fact_repairs`, which records any near-miss identifier that the user
simulator misquoted and that the runner repaired before the episode continued.

## Pilot outcome (interim, 2026-12-11)

The local pilot uses `ollama/qwen3.5:9b` as both agent and simulator
(`mfs`, `fcommerce`, `bank`, `telecom` × `C0`–`C3`, 1 trial per cell,
`max-steps 15`, 4 stratified tasks per domain = 16 cells / 64 episodes).
The first 10 cells (`mfs` ×4, `fcommerce` ×4, `bank` C0–C1) have completed
with **pass^1 = 0.0** in every cell (0/40 episodes); the remaining 6 cells
(`bank` C2–C3, `telecom` ×4) are still running. Failures so far are step
limits and missing outputs (plus wrong-tool/wrong-argument labels), not
scrape errors; 4 simulator phone-number repairs were logged and repaired
rather than crashing episodes, with 0 fact-error turns. This is pipeline
evidence from a local 9B model. It is not a launch ranking and must not be
merged into the leaderboard or cited as model coverage. The local runs stay
gitignored; `scripts/summarize_pilot.py` reports their contents.
