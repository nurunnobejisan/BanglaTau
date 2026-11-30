# BanglaTau Failure-Breakdown Report


Generated from `results/*.json` by `banglatau report`. Only provenance-valid, non-dry-run cells appear in the summary; rejected files are listed with their reason.

## Cell summary

| file | domain | condition | model | n_tasks | trials | pass^1 | mean_reward | mean_episode_s | compliance | cost_usd |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `bank_C0.json` | bank | C0 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | — | 1 | 0 |
| `bank_C1.json` | bank | C1 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | 339.3 | 0.9 | 0 |
| `bank_C2.json` | bank | C2 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | — | 1 | 0 |
| `bank_C3.json` | bank | C3 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | — | 1 | 0 |
| `fcommerce_C0.json` | fcommerce | C0 | ollama_chat/qwen3.5:9b | 3 | 1 | 0.3333 | 0.3333 | 121.9 | 1 | 0 |
| `fcommerce_C2.json` | fcommerce | C2 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | 332.9 | 1 | 0 |
| `mfs_C0.json` | mfs | C0 | ollama_chat/qwen3.5:9b | 3 | 1 | 0.3333 | 0.3333 | — | 1 | 0 |
| `mfs_C1.json` | mfs | C1 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | — | 1 | 0 |
| `mfs_C2.json` | mfs | C2 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | — | 1 | 0 |
| `week1-mfs-c2-limit3.json` | mfs | C2 | ollama_chat/qwen3.5:9b | 3 | 1 | 0 | 0 | — | 1 | 0 |
| `telecom_C0.json` | telecom | C0 | ollama_chat/qwen3.5:9b | 3 | 1 | 0.6667 | 0.6667 | 248.2 | 1 | 0 |
| `telecom_C1.json` | telecom | C1 | ollama_chat/qwen3.5:9b | 3 | 1 | 1 | 1 | 258.2 | 1 | 0 |
| `telecom_C3.json` | telecom | C3 | ollama_chat/qwen3.5:9b | 3 | 1 | 0.6667 | 0.6667 | 77.65 | 1 | 0 |

## Failure taxonomy (all cells)

| failure label | episodes |
|---|---:|
| `missing_output` | 29 |
| `wrong_language` | 10 |
| `wrong_args` | 1 |

## Failure labels per cell

| domain | condition | labels (episodes) |
|---|---|---|
| bank | C0 | `missing_output`×3 |
| bank | C1 | `missing_output`×3 |
| bank | C2 | `missing_output`×3, `wrong_language`×3 |
| bank | C3 | `missing_output`×3 |
| fcommerce | C0 | `missing_output`×2 |
| fcommerce | C2 | `missing_output`×3, `wrong_language`×3 |
| mfs | C0 | `missing_output`×2 |
| mfs | C1 | `missing_output`×3 |
| mfs | C2 | `missing_output`×3, `wrong_language`×3 |
| mfs | C2 | `missing_output`×2, `wrong_args`×1, `wrong_language`×1 |
| telecom | C0 | `missing_output`×1 |
| telecom | C1 | — |
| telecom | C3 | `missing_output`×1 |

## Failing episodes

| domain | condition | task | labels |
|---|---|---|---|
| bank | C0 | bank-0001 | `missing_output` |
| bank | C0 | bank-0002 | `missing_output` |
| bank | C0 | bank-0003 | `missing_output` |
| bank | C1 | bank-0001 | `missing_output` |
| bank | C1 | bank-0002 | `missing_output` |
| bank | C1 | bank-0003 | `missing_output` |
| bank | C2 | bank-0001 | `missing_output`, `wrong_language` |
| bank | C2 | bank-0002 | `missing_output`, `wrong_language` |
| bank | C2 | bank-0003 | `missing_output`, `wrong_language` |
| bank | C3 | bank-0001 | `missing_output` |
| bank | C3 | bank-0002 | `missing_output` |
| bank | C3 | bank-0003 | `missing_output` |
| fcommerce | C0 | fcommerce-0001 | `missing_output` |
| fcommerce | C0 | fcommerce-0002 | `missing_output` |
| fcommerce | C2 | fcommerce-0001 | `missing_output`, `wrong_language` |
| fcommerce | C2 | fcommerce-0002 | `missing_output`, `wrong_language` |
| fcommerce | C2 | fcommerce-0003 | `missing_output`, `wrong_language` |
| mfs | C0 | mfs-0002 | `missing_output` |
| mfs | C0 | mfs-0003 | `missing_output` |
| mfs | C1 | mfs-0001 | `missing_output` |
| mfs | C1 | mfs-0002 | `missing_output` |
| mfs | C1 | mfs-0003 | `missing_output` |
| mfs | C2 | mfs-0001 | `missing_output`, `wrong_language` |
| mfs | C2 | mfs-0002 | `missing_output`, `wrong_language` |
| mfs | C2 | mfs-0003 | `missing_output`, `wrong_language` |
| mfs | C2 | mfs-0001 | `missing_output` |
| mfs | C2 | mfs-0002 | `missing_output`, `wrong_language` |
| mfs | C2 | mfs-0003 | `wrong_args` |
| telecom | C0 | telecom-0001 | `missing_output` |
| telecom | C3 | telecom-0001 | `missing_output` |


## Rejected / quarantined files

| file | reason |
|---|---|
| `fcommerce_C1.json` | simulator_noncompliant |
| `fcommerce_C3.json` | simulator_noncompliant |
| `mfs_C3.json` | simulator_noncompliant |
