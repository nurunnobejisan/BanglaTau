# BanglaTau Leaderboard

> **Status: PARTIAL — v5.0.0 single-domain pilot only (mfs, C0/C2, 1 trial). No other cells are claimed.**
> This table is rendered **only from verified run artifacts** in `results/runs/`. Do not hand-edit scores.

## v5.0.0 Single-Domain Pilot (mfs, C0/C2) — verified local run

- **Taskset:** `v4.0` (manifest SHA256 recorded per artifact; verify with `banglatau verify-taskset v4.0`)
- **Domain:** `mfs` (Shapla Pay) — 60 tasks
- **Conditions:** C0 (English user) and C2 (Banglish/code-mixed user)
- **Simulator:** `mock/user` (`reference_user_spec=mock/deterministic-v1`, pinned in `configs/baseline_v5_pilot.yaml`)
- **Scoring:** `v2.0` (failure_bucket precedence: infra_error > pass > fidelity_failure > task_failure)
- **Model:** `ollama/qwen3.5:9b` (local, Ollama 0.40.19, digest `d63f830f28d5`, think disabled for deterministic tool loop)
- **Budget:** $0.00 external API spend
- **Trials:** 1 (pilot validation pass; not a 4-trial estimate)
- **max_steps:** 12

| Model | Domain | Condition | n_tasks | n_trials | pass^1 (reward=1) | task_failure | fidelity_failure | infra_error | External cost | Failure labels (raw) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| qwen3.5:9b (ollama, local) | mfs (Shapla Pay) | C0 (en) | 60 | 1 | 0/60 (0.0%) | 60 | 0 | 0 | $0.00 | missing_output=60, step_limit=60, wrong_tool=31, wrong_args=4 |
| qwen3.5:9b (ollama, local) | mfs (Shapla Pay) | C2 (bn-latn/banglish) | 60 | 1 | 0/60 (0.0%) | 60 | 0 | 0 | $0.00 | missing_output=60, step_limit=60, wrong_tool=35 |

**Artifacts (source of truth):**
- `results/runs/pilot_mfs_C0_full_t1_qwen3.5-9b.json`
- `results/runs/pilot_mfs_C2_full_t1_qwen3.5-9b.json`
- Smoke (5-task harness check): `results/runs/pilot_mfs_C0_smoke_t1_qwen3.5-9b.json`, `results/runs/pilot_mfs_C2_smoke_t1_qwen3.5-9b.json`
- Human audit sample (blank human fields): `results/audits/pilot_mfs_human_audit.jsonl`

**Reading the result (honest):** this pilot shows the harness runs end-to-end with clean artifact logging and zero infra errors on local Ollama. The model scored 0/60 on both C0 and C2 under this setup (ReAct agent, max_steps=12, think disabled) — failures are model/task-loop behavior (`missing_output` + `step_limit`), not harness crashes. This is a small single-domain pilot, not a publishable baseline and not a model ranking.

## Pending (not run / not claimed)

| Domain | C0 | C1 | C2 | C3 |
|---|---|---|---|---|
| mfs (Shapla Pay) | pilot (t1) ✅ | Pending | pilot (t1) ✅ | Pending |
| fcommerce (KenaBazaar) | Pending | Pending | Pending | Pending |
| bank (Kodom Bank) | Pending | Pending | Pending | Pending |
| telecom (Megh Telecom) | Pending | Pending | Pending | Pending |

Blocked/gated next steps:
- Full 4-trial C0–C3 matrix is gated on human CMI sign-off (issue #30) and reviewer confirmation.
- Scale from pilot to 4-trial C0–C3 only after CMI gold is finalized (`scripts/review_cmi_gold.py --finalize ...`).
- No external publishing (PyPI/HF) — gated (issue #20).

## How to reproduce the pilot

```bash
# verify taskset
uv run banglatau verify-taskset v4.0
# smoke (5 tasks, C0+C2)
uv run banglatau run --domain mfs --condition C0 --agent ollama/qwen3.5:9b --user mock/user --trials 1 --limit 5 --max-steps 20 --budget 0 --out results/runs/pilot_mfs_C0_smoke_t1_qwen3.5-9b.json
uv run banglatau run --domain mfs --condition C2 --agent ollama/qwen3.5:9b --user mock/user --trials 1 --limit 5 --max-steps 20 --budget 0 --out results/runs/pilot_mfs_C2_smoke_t1_qwen3.5-9b.json
# full single-domain pilot (60 tasks, C0+C2)
uv run banglatau run --domain mfs --condition C0 --agent ollama/qwen3.5:9b --user mock/user --trials 1 --max-steps 12 --budget 0 --out results/runs/pilot_mfs_C0_full_t1_qwen3.5-9b.json
uv run banglatau run --domain mfs --condition C2 --agent ollama/qwen3.5:9b --user mock/user --trials 1 --max-steps 12 --budget 0 --out results/runs/pilot_mfs_C2_full_t1_qwen3.5-9b.json
```

## Run Metadata (required for every submission)

- `model` / `model_revision` (or Ollama digest)
- `provider` (and $0 local-only confirmation where applicable)
- `taskset_version` and manifest SHA256
- `scoring_version`
- `seed` / `n_trials` / `max_steps`
- `budget_usd` / `external_api_spend_usd`
- code commit SHA
