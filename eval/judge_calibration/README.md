# Judge calibration

**Status:** schema and template only. **No calibration labels have been
collected yet.** The target is ~200 human labels, not 200 machine-generated
labels.

The automatic judges in `banglatau/judges.py` decide task success, CMI bucket,
register label, and first critical error. Calibration measures whether those
judgements agree with humans.

## Procedure

1. Use the 192-task `v1.0` core plus 8–20 deliberately ambiguous examples.
2. Have 2–3 native speakers independently label:
   - `task_success` (0/1)
   - `cmi_bucket` (`low` / `medium` / `high`)
   - `register_label` (`tui` / `tumi` / `apni` / `neutral`)
   - `first_error_source` (`none` / `agent` / `simulator` / `infra`)
3. Adjudicate disagreements; keep both original and adjudicated labels.
4. Merge the labels into the blind transcript export and run:

```bash
uv run banglatau annotate evaluate eval/human/export/blind_samples.jsonl \
  --out results/calibration_report.json
```

The report contains accuracy, Cohen's κ, Krippendorff's α, and confusion
matrices per dimension. A judge is not launch-eligible if any dimension has
fewer than 100 labels or κ below the threshold documented in the paper.

## Label schema

See `schema.json` and `labels_template.jsonl`. One JSON object per item:

```json
{
  "sample_id": "blind-...",
  "task_id": "mfs-0001",
  "annotator_id": "A1",
  "task_success": 1,
  "cmi_bucket": "medium",
  "register_label": "apni",
  "first_error_source": "none",
  "notes": ""
}
```

Do not include real names, phone numbers, NIDs, or model identities in this
file.

## Release rule

Publish the label file (pseudonymous IDs), the agreement report, and the judge
version/hash used for the comparison. Do not report judge accuracy without the
human label count and agreement statistics.
