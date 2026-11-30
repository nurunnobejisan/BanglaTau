# BanglaTau Failure-Breakdown Report


Generated from `results/*.json` by `banglatau report`. Only provenance-valid, non-dry-run cells appear in the summary; rejected files are listed with their reason.

## Cell summary

| file | domain | condition | model | n_tasks | trials | pass^1 | mean_reward | mean_episode_s | compliance | cost_usd |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `week1-mfs-c2-limit3.json` | mfs | C2 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | — | 1 | 0 |

## Failure taxonomy (all cells)

| failure label | episodes |
|---|---:|
| `missing_output` | 2 |
| `wrong_args` | 1 |
| `wrong_language` | 1 |

## Failure labels per cell

| domain | condition | labels (episodes) |
|---|---|---|
| mfs | C2 | `missing_output`×2, `wrong_args`×1, `wrong_language`×1 |

## Failing episodes

| domain | condition | task | labels |
|---|---|---|---|
| mfs | C2 | mfs-0001 | `missing_output` |
| mfs | C2 | mfs-0002 | `missing_output`, `wrong_language` |
| mfs | C2 | mfs-0003 | `wrong_args` |


## Rejected / quarantined files

| file | reason |
|---|---|
| `bank_C0.json` | manifest_sha256 mismatch |
| `bank_C1.json` | manifest_sha256 mismatch |
| `bank_C2.json` | manifest_sha256 mismatch |
| `bank_C3.json` | manifest_sha256 mismatch |
| `fcommerce_C0.json` | manifest_sha256 mismatch |
| `fcommerce_C2.json` | manifest_sha256 mismatch |
| `mfs_C0.json` | manifest_sha256 mismatch |
| `mfs_C1.json` | manifest_sha256 mismatch |
| `mfs_C2.json` | manifest_sha256 mismatch |
| `mfs_C3.json` | condition_fingerprint_sha256 mismatch |
| `telecom_C0.json` | manifest_sha256 mismatch |
| `telecom_C1.json` | manifest_sha256 mismatch |
| `telecom_C2.json` | manifest_sha256 mismatch |
| `telecom_C3.json` | manifest_sha256 mismatch |
| `web-data.json` | missing taskset_version |
