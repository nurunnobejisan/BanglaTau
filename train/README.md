# BanglaTau-Train

Training-only material for BanglaTau. Nothing in this tree is part of the
frozen v1.0 taskset: it is never read by `banglatau verify-taskset`, the
condition fingerprint, the leaderboard or `results/`.

## Layout

```
train/
  domains/<name>/       db.json + tools.py + policy.{en,bn}.md (+ tasks.jsonl copy)
  tasks/<name>.jsonl    generated train tasks (identical copy of the above)
  tasks/stats.json      counts produced by gen_train_tasks.py
  sft/                  (Phase 3+)
  configs/              (Phase 6+)
scripts/train/          generators and training entrypoints
```

- **In-domain**: `mfs`, `fcommerce`, `bank`, `telecom` reuse the frozen domain's
  `tools.py` and policies verbatim, but have a brand-new synthetic DB.
- **OOD**: `utility_bill`, `rideshare`, `eticket` are train-only domains with
  their own tools and bilingual policies.

## Build (Phase 1)

```bash
python scripts/train/build_train_dbs.py --seed 20261129
python scripts/train/gen_train_tasks.py --seed 20261129
banglatau oracle --root train          # replay every generated task
banglatau oracle --all                 # frozen set must stay 192/192
banglatau verify-taskset v1.0
```

Both scripts are deterministic: re-running with the same `--seed` produces
byte-identical files. `--seed` shifts the entity/persona sampling; the entity
banks and DB ranges are fixed and synthetic.

### Synthetic-data rules

- All brands, people and accounts are fictional.
- Phone numbers use suffixes `9xx` (train) while the frozen DBs use `1xx`.
- NID last-4s start at `9001`, DOBs use 1982–1988/2000–2001, and record ids
  use disjoint prefixes, so no test entity can leak into a train artefact.
- Name/occupation/city banks in `scripts/train/_banks.py` are disjoint from
  `scripts/taskgen.py`.
- `script` is `bangla|mixed` (the core `Task` schema has no `banglish` literal);
  Banglish surface forms are produced by condition C2's realism profile.

### Measured output (seed 20261129, from `train/tasks/stats.json`)

| split | tasks | policy traps | trap share |
| --- | ---: | ---: | ---: |
| 4 in-domain (520 each) | 2080 | 670 | 0.322 |
| 3 OOD (160 each) | 480 | 160 | 0.333 |
| **total** | **2560** | **830** | **0.3242** |

`banglatau oracle --root train` reports **2560 tasks, 0 failed**. Address form,
script, noise and difficulty are balanced per domain; exact counts are in
`train/tasks/stats.json`.

## Decontamination (Phase 2)

```bash
python scripts/train/decontam.py --report train/DECONTAM_REPORT.md \
  --json-out train/tasks/decontam.json
```

The checker fails on any test phone / NID+DOB pair / record id / persona /
`final_db_hash` found in a train artefact, any **word 8-gram** shared with a test
instruction or `required_outputs`, char 13-gram Jaccard above a configurable
limit (default `0.35`), or a MinHash near-duplicate of a test instruction
(threshold `0.80`). All thresholds are CLI flags. CI runs it on every PR.

Measured on the current committed artefacts (seed 20261129): **65 files and
43621 instructions/user-turns scanned; 0 entity hits, 0 hash hits, 0
word-8-gram hits, 0 char-Jaccard hits, 0 near-duplicate hits** — see
`train/DECONTAM_REPORT.md`.

The in-domain `tools.py`/policies are copied from the frozen domains, but their
example ids in docstrings/descriptions are rewritten to train ranges by
`build_train_dbs.py` so no test entity survives in a train file. Tool *logic*
is unchanged.

## Deterministic SFT export (Phase 3)

```bash
python scripts/train/export_sft.py --seed 20261129
```

Each of the 2560 train tasks is rendered under **C0–C3** (1 variant each),
giving **10240 samples** in `train/sft/<domain>.jsonl` plus `stats.json`.
User turns are produced by `BanglaRealismEngine` (opening, address form,
respelling, noise, digits/currency); C3 uses `policy.bn.md` and Bangla tool
descriptions. Assistant turns replay the golden actions on a fresh DB and
insert the **real** tool results, then state every `required_output` using one
of several per-language templates. Every sample is tagged with `task_id`,
`condition`, a `cmi` block and trap metadata.

Measured (`train/sft/stats.json`): address forms tui/tumi/apni =
3432/3404/3404; scripts bangla/mixed = 5148/5092; trap/non-trap = 3320/6920.
Assistant turns never use তুই and state all required outputs (checked by
`tests/test_export_sft.py`).

Tool calls are stored in an abstract `{"name","args"}` form. Phase 6b converts
them with `scripts/train/chat_template.py` → `to_openai_calls()` →
`tokenizer.apply_chat_template(..., tools=...)` so the token sequence matches
the vLLM tool-call parser; `tests/test_export_sft.py` round-trips the converter
and a stub tokenizer back to the same calls. A real model's own parser must be
supplied to `parse_native_tool_calls(parser=...)` when that tokenizer is
available (not measured here — no GPU/model download in CI).

**Known limitation:** the train instructions are English source strings, so a
Bangla-condition user turn combines a Bangla opener with the English goal; the
realism engine does not translate. Assistant replies are fully localised.

## Rejection sampling (Phase 4)

```bash
export HOSTED_VLLM_API_BASE=http://localhost:8000/v1   # set by the user, never in code
python scripts/train/rejection_sample.py \
  --agent hosted_vllm/teacher --user hosted_vllm/simulator \
  --samples 4 --max-episodes 2000 \
  --cache-dir train/rejection/cache
```

The entrypoint is a thin wrapper around `banglatau.runner.run_episode` on
**train tasks only**. A trajectory is kept only when reward = 1, script/address
form/numerals are faithful and all non-DONE user turns comply with the
condition. Failures are written to `failed.jsonl` with taxonomy labels for
Phase 5. The plan is deterministic, resumable through `progress.jsonl` plus the
existing `ResponseCache`, and capped by `--max-episodes` (local compute, no USD
budget). Non-local model ids are rejected.

The decision logic (`rejection_logic.py`) is unit-tested on CPU, and `--dry-run`
runs the full pipeline with mock models. **Teacher acceptance rates are not
measured** here: no local vLLM server or model weights were available in this
environment.

## DPO preference pairs (Phase 5)

```bash
python scripts/train/build_dpo.py
```

`build_dpo.py` creates `train/dpo/pairs.jsonl` from the gold SFT samples.
Rejected trajectories are either Phase 4 failures (when `train/rejection/` has
real local-teacher output) or deterministic corruptions of the gold trajectory:
PIN/OTP request, privacy leak, hallucinated number, skipped/reordered KYC,
তুই, wrong script, early end, wrong tool and wrong arguments. Chosen and
rejected always share `task_id` and `condition`.

Measured (`train/dpo/stats.json`): **10240 pairs, exactly 1024 per corruption
type**, `from_phase4 = 0` because no real teacher run was available here. All
corruptions are CPU unit-tested. Decontam remains clean on the expanded tree
(54 files / 43621 instructions, 0 hits).

## Base-model selection (Phase 6a)

```bash
python scripts/train/tokenizer_fertility.py --emit-commands
```

Tokens per word measured on 150 train-derived user turns per script (only
`tokenizer.json` was downloaded; no model weights, no paid APIs):

| model | Bangla | Banglish | mixed |
| --- | ---: | ---: | ---: |
| qwen2.5-7b | 2.6551 | 2.2159 | 1.9438 |
| qwen2.5-14b | 2.6551 | 2.2159 | 1.9438 |
| llama3.1-8b | 2.6693 | 1.9159 | 1.6771 |
| mistral-7b-v03 | 2.9098 | 2.3375 | 2.0376 |

Qwen2.5-7B and 14B share a tokenizer (identical fertility); Llama-3.1-8B is
slightly better on Banglish/mixed, Mistral worst on Bangla. **Zero-shot
baselines are not measured** — no local vLLM server or weights were available.
`--emit-commands` prints the exact `run-suite` commands to run them on a
**train-split dev subset** (20 tasks/domain, C0–C3, fixed simulator).

Install the training stack with `uv pip install -e ".[train]"` on a GPU Linux
host. The default/dev install and CI remain CPU-only.

## Training: SFT / DPO / GRPO (Phase 6)

Base model (chosen after 6a): **`Qwen/Qwen2.5-7B-Instruct`**. Install the heavy
stack only on the GPU host with `uv pip install -e ".[train]"`.

```bash
python scripts/train/sft.py  --dry-run   # CPU: data mix + card, no weights
python scripts/train/dpo.py  --dry-run   # CPU: pair provenance + card
python scripts/train/grpo.py --dry-run   # CPU: real env rollouts with a mock policy
# On a GPU host, drop --dry-run to run PEFT/TRL training.
```

- **6b SFT** (`configs/sft.yaml`): LoRA/QLoRA, loss **only** on assistant tokens
  (including tool-call tokens). `sft_logic.assistant_token_mask` is unit-tested
  with a stub tokenizer. General Bangla/tool data are optional local JSONL
  files; missing files are recorded as shortfalls rather than fabricated.
  Measured dry-run: **7680 rows** (75% BanglaTau sample of 10240) from the
  configured mix, 0 fabricated general rows. `--config` supports the
  flag-controlled low→high CMI curriculum (`cmi_curriculum: true`).
- **6c DPO** (`configs/dpo.yaml`): starts from the SFT adapter; β/LR/epochs in
  config. Measured dry-run: **10240 pairs**, 10 pair types.
- **6d GRPO** (`configs/grpo.yaml`): `grpo_env.py` is a real multi-turn env
  (reset → fresh DB + simulator, step → tool execution, done → standalone
  CPU-tested `reward.py` score). All seven reward weights are configurable.
  Measured CPU dry-run: **140 episodes** on train dev tasks, **140 successes**,
  mean reward **1.17**. TRL GRPO was chosen over verl/ART because its trainer
  accepts a reward function directly and lets our env drive multi-turn rollouts
  on a single node without a separate rollout service.

Every stage writes `model_card.json` with base model, data hashes, mix,
hyperparameters, seed and git SHA. GPU-only smoke tests are marked `slow` and
excluded from CI (`pytest -m "not slow"`).

**Hardware notes:** QLoRA 8B-class ≈ one 24 GB GPU; GRPO ≈ 1–2 A100/H100-class
GPUs for comfortable multi-turn rollouts. **Actual training and evaluation on
GPU are not measured** in this environment (Apple M5, no CUDA/vLLM/weights).

## Local evaluation (Phase 7)

```bash
DRY_RUN=1 bash scripts/train/eval_local.sh    # prints every command, no GPU needed

# Real run (on a GPU host with local model servers):
export HOSTED_VLLM_API_BASE=http://localhost:8000/v1   # supplied by the caller
export BANGLATAU_SIMULATOR=hosted_vllm/fixed-simulator
bash scripts/train/eval_local.sh
```

The harness evaluates in order **baseline → SFT → SFT+DPO → SFT+DPO+GRPO**,
then the CMI-curriculum, paired-C0–C3 and address-form-reward ablations. Every
stage uses the same fixed simulator, `trials=4`, `max_steps=30`, and the core
runner's fixed temperatures (agent 0.0, user 0.7). Each stage serves the model
with `vllm serve --enable-auto-tool-choice --tool-call-parser qwen`, runs
`banglatau run-suite` on the frozen v1.0 set **and** on a 20-task/domain OOD
train-dev subset (`BANGLATAU_DOMAINS=$PWD/train/domains`), then `compare` and
`export-summary` per condition. Any result with simulator compliance `< 0.90`
makes the run invalid (`record_provenance.py --check-only` exits 1).

Provenance is written to the **sidecar** `train/PROVENANCE.json`, keyed by the
result's existing `run_id`; result JSON bytes are never modified (per your
decision). **No evaluation numbers are reported here: no local vLLM model
server or weights were available**, so the harness's dry-run and sidecar logic
are tested but scores are "not measured".

## Novel metrics (Phase 8)

- **Action consistency across C0–C3:** `banglatau.metrics.action_consistency`
  compares each task's tool-call sequences as `(name, canonical(args))` pairs —
  Bangla digits are transliterated and keys sorted, so cosmetic differences do
  not count. A task is consistent only when the modal sequence agrees in all
  four conditions; the reported `action_consistency` is the mean trial-level
  share of trials matching that common sequence. It is aggregated from v2
  result files and included in `compare` with a paired bootstrap 95% CI over
  tasks and as a `summary.csv` column.
- **Address-form violation rate:** `address_violation_breakdown` reports the
  rule-based `address_violation` label (including never-তুই) separately per
  condition **and** per expected user address form, and appears in `compare`.

To support name+args comparison, `scoring.ScoreResult.detail` now also includes
an additive `tool_call_specs` list inside its existing free-form `detail` dict;
the **top-level v2 result JSON schema is unchanged** and older result files
fall back to name-only sequences. The training-side signal is flag-controlled
`paired_conditions: true` in `configs/sft.yaml`, which keeps C0–C3 samples of a
task in the same batch (use a batch size that is a multiple of four).

Both metrics are deterministic and rule-based; unit tests cover normalisation,
agreement/disagreement, CSV/compare integration and paired batching.

## Status

All phases 0–8 are implemented. Measured numbers in this README and
`train/reports/` come from files produced by the scripts above; anything that
required GPU weights or a local vLLM server is marked **not measured**.
