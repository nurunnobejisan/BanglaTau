# Human validation kit

**No human labels are committed yet.** These are templates and instructions.

Full protocol: [`docs/human-validation.md`](../../docs/human-validation.md).

## Quick start

```bash
# 1. Build the 192-task review sheet (idempotent; no labels are invented)
uv run python scripts/build_human_sample.py

# 2. Give each annotator a private copy of task_review_sheet.csv
#    and ask them to fill the rating columns.

# 3. Score agreement after at least two annotators return sheets
uv run python scripts/score_human_annotations.py \
  eval/human/task_review_sheet_A1.csv \
  eval/human/task_review_sheet_A2.csv \
  --out eval/human/agreement_report.json
```

## What gets rated

- **Task validity** (0/1): is this a plausible, unambiguous customer request?
- **Naturalness** (1–5): does the user text sound like real Bangla/Banglish?
- **Register fidelity** (1–5): does it consistently use the declared
  `তুই` / `তুমি` / `আপনি` form?
- **First critical error**: none, simulator, agent, or infra. Task/scorer
  problems go in `notes` and are excluded from judge calibration.
- **Confidence** (1–5).

## Transcripts

Task-text review is not enough for naturalness. After the pilot, export blind
transcripts and merge annotator ratings:

```bash
uv run banglatau annotate export --in results/ --out eval/human/export \
  --max-samples 200
uv run banglatau annotate evaluate eval/human/export/blind_samples.jsonl \
  --out results/calibration_report.json
```

The export writes model identities to
`blind_key_DO_NOT_SHARE.jsonl`; never give that file to annotators.

## Files

- `CODEBOOK.md` — rubric.
- `task_sample_v1.0.jsonl` — generated 192-task sample.
- `task_review_sheet.csv` — generated blank sheet.
- `agreement_report.json` — generated after real labels exist; do not commit a
  placeholder report.
