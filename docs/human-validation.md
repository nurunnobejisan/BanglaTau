# Human validation protocol

**Status:** kit ready; **no human labels have been collected yet.** The files in
`eval/human/` are templates, not evidence.

## Why this exists

Automated pass/fail scoring proves that a task is solvable and that the final
database state is correct. It does not prove that the simulated user sounds
like a real Bangla speaker, uses the right register, or that the task itself is
a plausible customer request. Those are human judgements.

The launch protocol collects three kinds of evidence:

1. **Task validity** — is this a realistic, unambiguous request a customer
   could make?
2. **Naturalness and register** — does the user turn sound like Bangla or
   Banglish, and does it consistently use `তুই` / `তুমি` / `আপনি`?
3. **Judge calibration** — do the automatic judges agree with humans on
   task success, CMI bucket, register label, and first critical error?

## Participants

- 2–3 native Bangla speakers.
- At least one participant familiar with Bangladeshi customer support
  (MFS, e-commerce, banking, or telecom).
- Participants must not be authors of the tasks they rate.
- Pay at least the local living wage for annotation time; record the rate in
  the release notes.
- Obtain informed consent for anonymised quotes and aggregate reporting.
- Do not collect names, phone numbers, NIDs, or other personal data in the
  annotation files. Use pseudonymous `annotator_id` values (`A1`, `A2`, ...).

## Sampling

- **Task validity:** all 192 tasks in the frozen `v1.0` core.
  `scripts/build_human_sample.py` generates the sheet.
- **Transcript naturalness/register:** after the pilot, export blind samples
  with `banglatau annotate export --max-samples 200`. The export strips model
  identities into a separate key file.
- **Judge calibration:** use the same 192 tasks plus 8–20 deliberately
  ambiguous/adversarial examples, for ~200 labels. Keep the calibration set
  disjoint from the examples used to tune the judge prompt.

## Rating scales

### Task validity (`task_valid_0_1`)

| Value | Meaning |
|---|---|
| `1` | A plausible customer request; goal and constraints are clear. |
| `0` | Implausible, ambiguous, contradictory, or unsolvable as written. |

If `0`, write the reason in `notes`.

### Naturalness (`naturalness_1_5`)

| Value | Meaning |
|---|---|
| `5` | Sounds like a real Bangladeshi customer; no awkward phrasing. |
| `4` | Mostly natural; minor awkwardness. |
| `3` | Understandable but clearly synthetic or stilted. |
| `2` | Unnatural; a native speaker would likely notice. |
| `1` | Not plausible Bangla/Banglish. |

### Register fidelity (`register_fidelity_1_5`)

Compare the user turns with the task's declared `address_form`:

| Value | Meaning |
|---|---|
| `5` | Consistent `তুই`/`তুমি`/`আপনি` throughout, including verb endings. |
| `4` | One minor slip that does not change the relationship. |
| `3` | Mixed forms; the relationship is inconsistent. |
| `2` | Frequent slips or a clearly wrong form. |
| `1` | Wrong register throughout. |

### First critical error (`first_error_source`)

Use the same label space as the automatic judge:

- `none` — no critical error.
- `simulator` — wrong fact, goal drift, unnatural turn, register break.
- `agent` — wrong tool, wrong policy, missing confirmation, unsafe action.
- `infra` — provider timeout, rate-limit exhaustion, malformed transport.

If the root cause is the task itself or the scorer, record it in `notes` and
exclude the item from judge calibration (or re-author the item). Do not invent
a new label that the judge cannot predict.

### Confidence (`confidence_1_5`)

`1` = guess, `5` = certain.

## Procedure

1. Run `uv run python scripts/build_human_sample.py` to create
   `eval/human/task_sample_v1.0.jsonl` and `eval/human/task_review_sheet.csv`.
2. Give each annotator a private copy of the sheet. Do not share other
   annotators' ratings.
3. Annotators rate independently. They may skip an item only if the task text
   is unreadable; record why.
4. After the first 20 items, hold a short calibration meeting. Do not change
   the rubric mid-round; if the rubric must change, restart the round.
5. Collect the sheets and run:
   ```bash
   uv run python scripts/score_human_annotations.py \
     eval/human/task_review_sheet_A1.csv \
     eval/human/task_review_sheet_A2.csv \
     --out eval/human/agreement_report.json
   ```
6. Adjudicate disagreements on `task_valid_0_1` and `first_error_source`.
   Preserve the original ratings and the adjudicated label separately.
7. For transcript samples, merge the returned ratings into
   `blind_samples.jsonl` under `annotator_ratings` and `human_labels`, then:
   ```bash
   uv run banglatau annotate evaluate eval/human/export/blind_samples.jsonl \
     --out results/calibration_report.json
   ```

## Agreement

Report:

- percent agreement;
- Cohen's κ for binary `task_valid_0_1`;
- Krippendorff's α for ordinal naturalness/register (or a clearly named
  ordinal approximation if the sample is too small);
- mean absolute difference for ordinal scales;
- disagreement themes and adjudication rate.

Do not report a single "human score" without the agreement statistics.

## Files

| File | Purpose |
|---|---|
| `eval/human/README.md` | quick operator instructions |
| `eval/human/CODEBOOK.md` | rubric and examples |
| `eval/human/task_sample_v1.0.jsonl` | machine-readable 192-task sample |
| `eval/human/task_review_sheet.csv` | blank rating sheet |
| `eval/human/agreement_report.json` | generated agreement report (not committed until real labels exist) |
| `eval/judge_calibration/` | calibration schema and template |

## Release rule

A launch claim may say "human-validated" only when:

- all 192 core tasks have at least two independent ratings;
- agreement is reported;
- disagreements are adjudicated;
- the annotation files and the agreement report are published (with
  pseudonymous annotator IDs);
- the paper describes the annotator pool and payment.
