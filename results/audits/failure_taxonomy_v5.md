# Failure taxonomy — BanglaTau v5.0.0 evidence run

> Generated 2026-12-04T19:21:37+00:00 from **real run artefacts only**. No number here is hand-written; missing inputs are marked as missing.

## Scope & provenance

- Result files read: **14**
- Taskset versions present: `{"v2.0": 14}`
- Runs on the active `v5.0` taskset: **0**
- Transcript granularity available: **14** runs, aggregate-only: **0** runs
- **No verified v5.0 benchmark rows exist yet.** This taxonomy describes the pilot artefacts listed below and must not be read as a v5.0.0 baseline score. The pre-flight gate (CMI human review) is the blocker.

### Cross-references

| Source | Status | Detail |
|---|---|---|
| CMI gold set | found | 0/60 reviewed |
| Pilot human audit | missing | no human pilot audit file was found; nothing was imputed |

## Model outcomes (strict separation)

| Bucket | Episodes | Notes |
|---|---:|---|
| pass | 11 | reward == 1 |
| task_failure | 31 | wrong DB state, missing info, forbidden tool/policy |
| fidelity_failure | 0 | language/register/CMI mismatch only |
| unlabeled_failure | 0 | failed with no stored taxonomy label |
| infra_error | 0 | **excluded from model denominator** (retries: 0) |
| model_denominator | 42 | episodes - infra_error |

Model pass rate over the model denominator: **0.2619**

## Top failure modes per domain × condition (C0–C3)

| Domain/Cond | Pass | Task | Fidelity | Infra | Top labels |
|---|---:|---:|---:|---:|---|
| bank/C0 | 0 | 3 | 0 | 0 | missing_output×3 |
| bank/C1 | 1 | 2 | 0 | 0 | missing_output×2 |
| bank/C2 | 0 | 3 | 0 | 0 | missing_output×3, wrong_language×2 |
| bank/C3 | 0 | 3 | 0 | 0 | missing_output×3 |
| fcommerce/C0 | 1 | 2 | 0 | 0 | missing_output×2 |
| fcommerce/C1 | 0 | 3 | 0 | 0 | missing_output×3 |
| fcommerce/C2 | 2 | 1 | 0 | 0 | address_violation×1, missing_output×1, step_limit×1 |
| fcommerce/C3 | 1 | 2 | 0 | 0 | missing_output×2 |
| mfs/C0 | 1 | 2 | 0 | 0 | missing_output×2 |
| mfs/C1 | 0 | 3 | 0 | 0 | missing_output×3 |
| mfs/C2 | 0 | 3 | 0 | 0 | missing_output×3, wrong_language×3, step_limit×1 |
| mfs/C3 | 0 | 3 | 0 | 0 | missing_output×3 |
| telecom/C0 | 3 | 0 | 0 | 0 | — |
| telecom/C1 | 2 | 1 | 0 | 0 | missing_output×1 |

## Recurring failure modes (ranked)

| Rank | Label | Count | Category |
|---:|---|---:|---|
| 1 | `missing_output` | 31 | judge/regex blind spot (required-output matching) |
| 2 | `wrong_language` | 5 | language-fidelity regex (script matching) |
| 3 | `step_limit` | 2 | task ambiguity or episode-budget edge case |
| 4 | `address_violation` | 1 | language-fidelity regex (register/tui rule) |

## Language-fidelity gaps

- Agent script mismatches: **10**
- Register disagreements (detected ≠ expected, where both known): **19** / 30 checked
- Code-mixed token occurrences (Latin+Bangla in one token): **122**

> Banglish spelling-variant scoring needs the external normalizer lexicon. With the builtin fallback only script/register/code-mixing are measured; candidate tokens go to the human review queue instead of being auto-scored.

## Suspected task / scorer issues (queued, never auto-applied)

| Task | Label | Occurrences | Category | In active taskset |
|---|---|---:|---|---|
| `bank-0002` | `missing_output` | 4 | judge/regex blind spot (required-output matching) | yes |
| `bank-0003` | `missing_output` | 4 | judge/regex blind spot (required-output matching) | yes |
| `fcommerce-0001` | `missing_output` | 4 | judge/regex blind spot (required-output matching) | yes |
| `mfs-0001` | `missing_output` | 4 | judge/regex blind spot (required-output matching) | yes |
| `mfs-0002` | `missing_output` | 4 | judge/regex blind spot (required-output matching) | yes |
| `bank-0001` | `missing_output` | 3 | judge/regex blind spot (required-output matching) | yes |
| `mfs-0003` | `missing_output` | 3 | judge/regex blind spot (required-output matching) | yes |
| `fcommerce-0002` | `missing_output` | 2 | judge/regex blind spot (required-output matching) | yes |
| `fcommerce-0003` | `missing_output` | 2 | judge/regex blind spot (required-output matching) | yes |

Full evidence and review checkboxes: [`proposed_task_patches.md`](proposed_task_patches.md). Adopting any of these changes the task/scorer version and therefore requires a baseline re-run on `v5.1.0` (never an in-place edit of v5.0.0).

## Offline re-scoring audit

- Rows checked: **42** (unresolved task ids: 0)
- Reward mismatches stored vs recomputed: **0**
- `missing_output` labels that now match: **0**

Re-scored offline from saved transcripts against the active taskset. db_match uses the stored final_db_hash; hit_step_limit/budget flags are not re-derivable from a transcript, so this is a component-level audit, not a full replay.

