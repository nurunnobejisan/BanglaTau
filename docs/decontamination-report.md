# BanglaTau Cross-Split Decontamination & Leakage Report

Generated deterministically by `uv run python scripts/audit_leakage.py`.

Status: **PASS**

## Thresholds
- Exact normalized instruction match: `0` allowed
- Word `8`-gram overlap: `0` allowed
- Normalized Banglish token Jaccard similarity: `<= 0.72`
- Identical non-empty `expected_actions` signature (`tool + args`): `0` allowed
- Shared `final_db_hash` between `train/` and `eval/`: `0` allowed

## Audit Counts

| Metric | Count |
|---|---:|
| `eval_tasks_scanned` | 228 |
| `train_tasks_scanned` | 2560 |
| `exact_instruction_hits` | 0 |
| `word_8gram_hits` | 0 |
| `banglish_jaccard_hits` | 0 |
| `expected_actions_hits` | 0 |
| `final_db_hash_hits` | 0 |

## Findings

Zero leakage detected across all `train/` and `eval/` tasksets.
