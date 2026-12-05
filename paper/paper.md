# BanglaTau: a localized, executable Tool-Agent-User benchmark for Bangla and Banglish

## Abstract

## 1. Introduction

## 2. Related work

## 3. Benchmark design
### 3.1 Domains and tools
### 3.2 Tasks and oracle
### 3.3 Conditions C0-C3
### 3.4 Metrics: pass^k and language fidelity

### 3.5 Human validation and versioned held-out set

Automatic metrics are grounded in human judgment before any domain expansion or
training work (milestone `feat/v5.1-human-validated-eval`, issue #30):

- Human evaluation rubric: [`docs/ANNOTATION_GUIDE.md`](../docs/ANNOTATION_GUIDE.md) — four dimensions (`language_quality`, `register_appropriateness`, `policy_compliance`, `task_success`) with Bangla/Banglish anchor examples.
- Human-vs-automated agreement: [`docs/HUMAN_VALIDATION_REPORT.md`](../docs/HUMAN_VALIDATION_REPORT.md) — Cohen's kappa, Krippendorff's alpha, confusion matrices, precision/recall, false-positive/false-negative rates by domain and condition C0–C3, and a trajectory-backed error taxonomy.
- CMI gold-set validation: [`results/audits/cmi_gold_validation.json`](../results/audits/cmi_gold_validation.json) — tagger precision/recall/F1 and confusion matrix against the frozen `tests/data/cmi_gold.jsonl`.
- Versioned held-out set: [`configs/heldout_v5.1.json`](../configs/heldout_v5.1.json) and [`data/heldout/v5.1.0/manifest.json`](../data/heldout/v5.1.0/manifest.json) — `v5.1.0-heldout`, disjoint from the dev-cal calibration/error-analysis slice, `tuned_on_baseline_models: false`, SHA-256 checksums of every task file.

## 4. Experiments

## 5. Results

## 6. Discussion and limitations

## References

See `references.bib`.
