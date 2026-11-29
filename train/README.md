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

Measured on the committed artefacts (seed 20261129): **44 files and 5120
instructions scanned; 0 entity hits, 0 hash hits, 0 word-8-gram hits, 0
char-Jaccard hits, 0 near-duplicate hits** — see `train/DECONTAM_REPORT.md`.

The in-domain `tools.py`/policies are copied from the frozen domains, but their
example ids in docstrings/descriptions are rewritten to train ranges by
`build_train_dbs.py` so no test entity survives in a train file. Tool *logic*
is unchanged.

## Roadmap

Phases 3–8 add SFT export, rejection sampling, DPO, training scripts, local
evaluation and novel metrics. This README is updated with measured results as
each phase lands.
