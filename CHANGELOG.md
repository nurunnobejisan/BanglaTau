# Changelog

## 2.1.0 (2026-11-30)

> **Task set:** expanded — frozen taskset **v2.0** now holds **336 scenarios** (mfs 96 / fcommerce 90 / bank 79 / telecom 71). Harness + dataset + reporting release.

### Added
- **Dataset expansion to 336 tasks (+96):** 24 new *Adversarial Policy & Typo-Heavy C3+* tasks per domain (OTP/PIN-bypass and fee-waiver social-engineering traps, ineligible-refusal probes, phonetic Banglish with typos, Sylheti/Chattogram phrasing, mixed Bangla–ASCII numerals). Oracle replay **336/336**; manifest re-frozen (`scripts/gen_v21_expansion.py`, idempotent).
- **`banglish-normalizer` ablation support:** optional `--normalize-banglish` flag on `run`/`run-suite`; uses `nurunnobejisan/banglish-normalizer` when installed (`pip install "banglatau[normalizer]"`, git direct-reference) with a graceful deterministic built-in lexicon fallback (`banglatau/normalizer.py`). Normalization is recorded per run and per episode (`normalize_banglish: bool`) so raw-vs-normalized `pass^k` gains are measurable; per-episode `final_db_hash` is now exported for trajectory diffing.
- **Concurrent evaluation:** `--workers N` on `banglatau run` and `banglatau run-suite`. With `workers > 1`, tasks within a cell run on a thread pool, each with its own agent/simulator pair sharing a thread-safe `ResponseCache` and `BudgetGuard`; `workers = 1` keeps the exact prior sequential path.
- **Latency metrics:** per-episode `duration_s` in score detail and transcripts; `aggregate.mean_episode_s` and run-level `duration_s` / `workers` in result JSONs; `mean_episode_s` in `banglatau score` summaries.
- **`banglatau report`:** Markdown failure-breakdown report from `results/` — cell summary (pass^1, mean reward, mean episode seconds, compliance, cost), failure-taxonomy totals derived from per-task trials, failing-episode listing, and rejected/quarantined files with provenance reasons (`--json` for machine-readable output).
- Deterministic transcript ordering (sorted by task id, trial) and per-episode `duration_s` in transcripts.

### Fixed
- **Simulator script/address-form drift fixed — full 16/16 matrix un-quarantined:** `prompt_constraints` now marks the script rule *and* the address-form rule as highest-priority with explicit negative constraints (e.g. "NEVER use আপনি/তুমি..."), and no longer injects romanized-spelling examples into Bangla/mixed profiles. Root cause of the quarantined cells was the 9B user simulator mirroring romanized spellings and drifting address forms mid-episode. Fresh-cache `seed 1` re-runs under the new fingerprint are **valid for all three former quarantine cells** (mfs C3, fcommerce C1, fcommerce C3 — compliance 1.0 each): the 16-cell pilot matrix is fully measured.
- `BudgetGuard.charge()` and `ResponseCache.get()/put()` are now lock-guarded for concurrent workers.
- README: added Mermaid architecture diagram, dataset schema specification, sweep/report recipes; failure-taxonomy docs now match the implemented labels.
- Minor ruff cleanups in `banglatau/webexport.py`.

## 2.0.0 (2026-11-29)

> **Task set:** unchanged — still taskset **v1.0** (192 scenarios, same manifest/fingerprint hashes).
> v2.0.0 is a tooling + result-schema release, so v2 results report `banglatau_version: 2.0.0` with `taskset_version: v1.0`.

Stage 3 evaluation suite & breaking result-schema/provenance release (`192` unique scenarios; oracle replay **192/192**; **286** tests passing, **92.85%** coverage).

### Breaking changes
- **Result JSON schema & leaderboard provenance:** Result files now record `taskset_version`, `manifest_sha256`, `condition_fingerprint_sha256`, `banglatau_version`, `litellm_version`, temperatures, `max_steps`, `trials`, `simulator_compliance`, and `mean_runtime_cmi`. `banglatau leaderboard build` rejects v1.x result files that lack or mismatch these provenance fields, as well as runs with simulator compliance `< 0.90`.

### Added
- `banglatau run-suite`: run an agent across domains and conditions `C0`–`C3` with a shared `BANGLATAU_BUDGET_USD` cap and `--cache-dir` resume support.
- `banglatau compare`: paired cross-condition analysis (`C1`–`C3` vs `C0`, plus `C3` vs `C1`) with 10,000-resample paired bootstrap 95% CIs.
- `banglatau export-summary`: export `results/summary.csv` with `pass^k`, language fidelity, simulator compliance, runtime CMI, failure counts, and cost.
- Runtime word-level CMI (`user_turns_cmi`) and simulator script-compliance tracking.
- Two-tier English lexicon (`en_common.txt` + `web2`) and script-aware loanword tagging in `banglatau/cmi.py`.
- Extended `failure_taxonomy()` labels: `wrong_language`, `address_violation`, `step_limit`, `budget_abort`, `simulator_noncompliant`.

### Fixed
- `ResponseCache.key()` now includes `tools`, `temperature`, `trial_index`, and `namespace` (with optional disk cache), fixing `pass^k` collapsing to `pass^1` on trials `2..k`.
- `LLMUserSimulator.respond()` now extracts `reply.get("content")` from `CachedChatModel.complete()` dicts and handles `None`/empty content.

## 1.0.0 (2026-11-29)

Frozen, reproducible v1.0 release (`192` unique scenarios across 4 domains; oracle replay **192/192**).

### Task Counts
- `bank`: 43 (`bangla`: 22, `mixed`: 21)
- `fcommerce`: 54 (`bangla`: 27, `mixed`: 27)
- `mfs`: 60 (`bangla`: 30, `mixed`: 30)
- `telecom`: 35 (`bangla`: 18, `mixed`: 17)
- **Total:** **192** unique scenarios (`768 × k` episodes per leaderboard run across C0–C3)

### Language Conditions (C0–C3)
| Condition | Key | User dialogue | Policy + DB | Tool schemas |
|---|---|---|---|---|
| `C0` | `en` | English | English | English |
| `C1` | `bn-user` | Bangla (`bangla` / `mixed`) | English | English |
| `C2` | `banglish-user` | Banglish (high noise) | English | English |
| `C3` | `bn-full` | Bangla (`bangla` / `mixed`) | Bangla | Bangla |

### Manifest & Fingerprint
- **Condition fingerprint SHA-256:** `sha256:175c6aafaabf324a4117d5cd10faef4f1f9ef82a20ce1f9d4fcb5ccb8190c0f3`
- **File SHA-256 hashes:**
  - `domains/bank/tasks.jsonl`: `sha256:f1c10cea07d5dd40fc0f43d993a1951744079d1cc00d6f77d7dfcef969bc9ba0`
  - `domains/bank/db.json`: `sha256:889636a07be8f12baf5cebd23df2ba0076f745f8b38114383d2bc0a5e53883f6`
  - `domains/bank/policy.en.md`: `sha256:49723eb0e1b00dd3a3cd645b1241957505c69f2e425d5a50ff5963198e21f087`
  - `domains/bank/policy.bn.md`: `sha256:a9dfad04f75fd954b90deca9cbeef8016093f97eb47e7d2c1f2b3b2b55797a97`
  - `domains/bank/tools.py`: `sha256:b47c3dde5008f37ba2a6f91aa6dc7b4b61cc4d43a2987e72d30a5372c8ff5e3b`
  - `domains/fcommerce/tasks.jsonl`: `sha256:25d608ef20b7321cc5fc947a3723ed0f03c0d6f22e1b845df075f0cd4cd41cee`
  - `domains/fcommerce/db.json`: `sha256:405840b679920526bbd256bae5173f226610af26f30a659b062284acb2c641e8`
  - `domains/fcommerce/policy.en.md`: `sha256:5a6d70d67879e388343d4ac05cec75f0c10bada9addb807443710ab0ad0b91a0`
  - `domains/fcommerce/policy.bn.md`: `sha256:44a660daa92f50cd3a5e7a58c80b7e07d8cdcbc8b4209527fdefa23f7024fa5f`
  - `domains/fcommerce/tools.py`: `sha256:5c8ca395970524bcc2695f3cf53d98d8f73b7d4dc062422ebd641ade531f1faa`
  - `domains/mfs/tasks.jsonl`: `sha256:1115d5419904c0f1982e3fd2974fb21430e6ccc6c2f676deb35b067eb09efc1c`
  - `domains/mfs/db.json`: `sha256:fc95fbfaa2f2d697656c5cb02ef2664b0da1f562e32ecaaec7730dba9b933cd5`
  - `domains/mfs/policy.en.md`: `sha256:50838d7ea16a82476b78a0adc5eeff40fefca25a600f61216de805c917248cf6`
  - `domains/mfs/policy.bn.md`: `sha256:d6876c730998c06b2c602e19a4dd2c016b080a61216e89ad9b19d1d2dd3ea80a`
  - `domains/mfs/tools.py`: `sha256:2064ce3eb1edb336935307c267412b986add296ff7450da994fd538f09abc05a`
  - `domains/telecom/tasks.jsonl`: `sha256:3107676632fe91a65ed3d85b9d26e4b0e7681885859debace431cf6df8c09bde`
  - `domains/telecom/db.json`: `sha256:fa6beca6305f945de3f21d67094807f193ff43941ba7ed90e84d90cc3558f704`
  - `domains/telecom/policy.en.md`: `sha256:7fe76806f8a368815d896aad77d6cf65fc1927d747ac222a0d31c5a4e5e52ed4`
  - `domains/telecom/policy.bn.md`: `sha256:7dc8ed5c280de00e82ec46276da12223120efc3a51b4823c68591f8c5a774b11`
  - `domains/telecom/tools.py`: `sha256:5db41d94dc92bad7d4fea9d20ba91dee1ca8d2b58119266b8f18eb858029af56`

## 0.1.0 (2026-11-28)

- Initial release: 4 domains, 251 tasks, C0-C3 conditions, 93% test coverage.
- CLI: oracle, run, score, leaderboard, conditions, tasks, export-hf.
