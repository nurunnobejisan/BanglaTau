# Changelog

## 1.0.0 (2026-12-22)

Version standardized to `1.0.0`: `pyproject.toml`, both READMEs and
`dashboard/package.json` were moved off `21.0.0` in the release commit; this
completes the sync across `__version__`, `uv.lock`, `CITATION.cff`,
`hf/README.md` and `leaderboard/data/banglatau-data.json` so
`scripts/check_release_sync.py` passes again. No task, manifest, score or
leaderboard-number changes.

## Unreleased — launch-readiness remediation (2026-12-10)

No frozen task or manifest hash changes. `v1.0` remains byte-identical; fixes
will ship as `v1.1` after the pilot.

- **Launch scope fixed:** credible launch is `C0`–`C3` × frozen 192-task
  `v1.0` core (`mfs`, `fcommerce`, `bank`, `telecom`). `C4`–`C24` and the
  2,871-task canonical suite are explicitly experimental.
- **Security:** shell/OS/meta execution is fail-closed. `C11`, `C15`, and `C18`
  require the offline container (`BANGLATAU_SANDBOX_MODE=container` with
  `--network none`) or an explicit `BANGLATAU_ALLOW_HOST_EXECUTION=1`
  development opt-in. Docker runs add `--pids-limit`, `--cap-drop=ALL`, and
  `no-new-privileges`. Every result records `sandbox_mode`,
  `in_sandbox_container`, and `host_execution_opt_in`; the leaderboard
  rejects host-opt-in results.
- **Budget:** default guard raised from `$5` to `$50`. Resolution order is an
  explicit `--budget`/config value, then `BANGLATAU_BUDGET_USD`, then `$50`
  (the offline compose profile sets the env var to `0`).
- **Simulator provenance:** real runs without `--user` use the pinned
  `openai/gpt-4.1-mini`; results record `user_model`, `user_model_source`, and
  `user_model_pinned`.
- **Simulator fidelity:** a near-miss phone/account/NID is repaired to the
  exact known value before the agent sees it (ambiguous matches are left
  alone), and every repair is logged as `simulator_fact_repairs`. The `v1.0`
  simulator prompt stays byte-identical because it is part of the condition
  fingerprint.
- **Simulator fidelity (token-level):** near-miss detection and repair are
  now token-based (including dashed dates and 7-digit accounts), so a dropped,
  added, or wrong number is caught even when the correct value also appears
  in the same turn. Numbers that are valid in context — recipient/carrier
  numbers in known facts or task instructions — are never "repaired" into
  another fact's number.
- **Pilot harness:** added `scripts/build_pilot_sample.py`, a 16-task
  stratified sample (`eval/pilot/`), and `--task-ids` / `--task-ids-file`
  filters for `run` and `run-suite`. Empty selections are errors, the file
  must cover every requested domain, and suite resume only reuses cells whose
  recorded selection/agent/user/trials match the request. The local-model
  pilot (`ollama/qwen3.5:9b`, 16 cells) completed at pass^1 0.0 (0/64) with
  4 logged simulator repairs — pipeline evidence only, not a ranking.
- **Design skills setup:** installed `impeccable`, `design-taste-frontend`,
  and `web-design-guidelines` (recorded in `skills-lock.json`), added
  `DESIGN.md`/`CLAUDE.md` frontend rules and Playwright MCP in
  `opencode.json`.
- **Human validation:** added the 192-task sheet, codebook, agreement script,
  and protocol. No labels are included.
- **Judge calibration:** added the label schema, template, and documentation.
- **Contamination:** added the canary token/scanner and a 48-task sealed
  holdout commitment. The split and salt stay private.
- **Paper:** replaced the skeleton with a real draft that separates verified
  infrastructure from unmeasured model quality.
- **References:** removed the unverified BanglaBench entry; remaining arXiv
  ids are checked by `scripts/verify_references.py`.
- **Docs:** added `PLAN.md`, `docs/RELEASE_READINESS.md`, and
  `docs/human-validation.md`; marked `docs/AUDIT.md` as historical; removed
  Fiverr/social CTAs from the research README.
- **PRs:** merged #44 (new-task issue form) and #45 (formatted BD phone
  scrubbing); #39/#43 were already closed.

## 21.0.0 (2026-12-07)

**`BanglaTau-AgriFin`** release (`v21.0`), scaling from `2,071` to **2,871** experimental canonical tasks across `C0`–`C24` (`28` SHA-256 frozen manifests, `9` synthetic domains + cross-domain, `292` bilingual policy circulars) while preserving 100% byte-identical immutability of all 27 historical manifests (`v1.0` through `v20.0-2000`):

- **`v21.0` (`BanglaTau-AgriFin`, `C24`):** Added Domain 9 `agrifin` (**`KrishiLoan`** — deterministic JSON + 7-table SQLite schema, 10 typed Pydantic tools with mandatory `verify_farmer_identity` pre-condition gating, 30 bilingual policy circulars `CIR-AGRI-2026-01`..`30`), registered Condition `C24` (`agrifin-seasonal-credit`), generated **800** unique tasks in `eval/v21.0-agrifin/` (200 seasonal crop-cycle repayments & 4% rebates, 200 flood/cyclone moratoriums, 180 cooperative joint-liability ledgers, 120 subsidy vouchers via `Shapla Pay`, 100 refusal/KYC-bypass guardrails), refreshed `eval/federation_manifest.json` and synchronized the live Visual Observatory.

## 20.0.0 (2026-12-06)

Flagship **`BanglaTau-2000`** Federated Living Standard release (`v16.0` → `v20.0`), scaling to **2,071** tasks across `C0`–`C23` while preserving 100% byte-identical immutability of all historical manifests (`v1.0` **192/192** through `v15.0-apex`):

- **`v20.0` (`BanglaTau-2000`, `C23`):** Added 100 full-stack autonomous capstone tasks in `eval/v20.0-2000`, cryptographically signed Federated Benchmark Registry (`banglatau/federation/`, `eval/federation_manifest.json`, `.github/workflows/verify-federated.yml`), `BanglaTau-Agent-v2` (4B & 9B) trajectory-invariant Colab T4 GRPO recipe (`notebooks/train_banglatau_agent_v2.ipynb`, `modelfiles/BanglaTau-Agent-v2-{4B,9B}.Modelfile`), and the `v2.1 → v20.0` Longitudinal Observatory UI.
- **`v19.0` (`BanglaTau-Field`, `C22`):** Added deterministic PII scrubber & production trace compiler (`banglatau/field/`, `banglatau replay-import`), schema-validated bilingual `ComplianceWorkProduct` verifier, and 100 oracle-verified `C22` tasks in `eval/v19.0-field`.
- **`v18.0` (`BanglaTau-SouthAsia`, `C21`):** Added multi-script normalizer bridge with entity-ID protection, parallel isomorphic prompt generator across 10 South Asian locales, Multilingual Safety & Parity Index (`MSPI`, `banglatau/multilingual/`), and 100 oracle-verified `C21` tasks in `eval/v18.0-southasia`.
- **`v17.0` (`BanglaTau-Causal`, `C20`):** Added formal pre-condition state-machine invariant verifier (`banglatau/verify/invariants.py` separating `outcome_pass` vs. `trajectory_pass` / `scrappy_win`), 4-way causal fault attribution (`banglatau diagnose`, `banglatau/verify/causal.py`), and 100 oracle-verified `C20` tasks in `eval/v17.0-causal`.
- **`v16.0` (`BanglaTau-A2A`, `C19`):** Added local Agent2Agent JSON-RPC 2.0 peer runtime (`/.well-known/agent.json`, signed `AgentCard`s, `ZeroTrustBoundaryMonitor` against impersonation, PII leakage, and cascade injections in `banglatau/a2a/`) and 100 oracle-verified `C19` tasks in `eval/v16.0-a2a`.

## 15.0.0 (2026-12-06)

Sovereign **`BanglaTau-Apex`** release (`v11.0` → `v15.0`), scaling to **1,571** tasks across `C0`–`C18` while preserving 100% byte-identical immutability of historical manifests (`v1.0` **192/192** through `v10.0-1000` **1071/1071**):

- **`v15.0` (`BanglaTau-Apex`):** Added 100 cross-paradigm sovereign tasks in `eval/v15.0-apex` (1,571 canonical tasks total), step-level SHA-256 Merkle trajectory proofs & zero-PII compliance exporter (`banglatau/merkle.py`, `banglatau/core/merkle.py`), free Colab T4 Unsloth/GRPO training notebook (`notebooks/train_banglatau_agent_9b.ipynb`), local `ollama create` config (`modelfiles/BanglaTau-Agent-9B.Modelfile`), and v15 Longitudinal Benchmark Observatory UI.
- **`v14.0` (`BanglaTau-Meta`, `C18`):** Added `AgentBuilderEvaluator` (AST safety + sandboxed `pytest`/`mypy` verification), `AdversarialRedTeamRunner` (multi-turn Bangla/Banglish mutation probes + JSONL export), and 100 oracle-verified `C18` tasks in `eval/v14.0-meta`.
- **`v13.0` (`BanglaTau-Continual`, `C17`):** Added `EpisodicMemoryStore` (bounded SQLite + vectorless BM25), `ContinualStreamRunner` (30-day stateful streams with mid-stream circular drift), `continual_gain` & `policy_retention` metrics (`banglatau/metrics.py`), and 100 oracle-verified `C17` tasks in `eval/v13.0-continual`.
- **`v12.0` (`BanglaTau-B2B`, `C16`):** Added multi-party B2B negotiation & escrow coordinator (`banglatau/b2b/`), `score_b2b_episode` judge (contract compliance, Pareto efficiency, privacy isolation, escrow DB hash), and 100 oracle-verified `C16` tasks in `eval/v12.0-b2b`.
- **`v11.0` (`BanglaTau-OS`, `C15`):** Added `OSEnvironmentController` (`banglatau/os_env/`) with isolated workspaces, path-traversal guards, `run_shell`, `read_file`, `write_file`, `parse_bangla_pdf`, `query_csv`, canonical CSV/JSON/SQLite/NFC hashing (`banglatau/hashing.py`), and 100 oracle-verified `C15` tasks in `eval/v11.0-os`.

## 10.0.0 (2026-12-06)

Flagship **`BanglaTau-1000`** unified benchmark release (`v3.0` → `v10.0`), preserving 100% byte-identical immutability of historical manifests (`v1.0` **192/192** through `v9.0-forge`):

- **`v10.0` (`BanglaTau-1000`):** Added Domain 8 `health_ed` (`ShasthoDesk` & `ShikkhaHub`, 50 strictly non-clinical admin tasks + mandatory clinical-advice refusals), `eval/v10.0-crossborder` (60 paired `bn-BD` vs `bn-IN` tasks), `eval/v10.0-1000` (**1,071** deduplicated, leakage-audited, oracle-verified canonical tasks across all 8 domains + cross-domain + `C0`–`C13`), `eval/v10.0-lite` (100 stratified tasks), `BTI-1000` composite index (`banglatau/scoring/composite.py`), cryptographic attestation bundles (`banglatau/attest.py`), blind Elo/Bradley-Terry Arena (`banglatau/arena.py`), LaTeX monograph generator (`paper/main.tex`), and `scripts/check_release_sync.py`.
- **`v9.0` (`BanglaTau-Swarm & Forge`, `C13`):** Added `SeededChaosProxy` + `MultiMCPSwarmHarness` (`banglatau/swarm/`, 36 multi-MCP chaos tasks in `eval/v9.0-swarm`) and 7-stage deterministic meta-verifier (`banglatau/forge/verifier.py`, 15 domain-creation specs in `eval/v9.0-forge`).
- **`v8.0` (`BanglaTau-FullDuplex & Entity`, `C12`):** Added 40 ms frame-clock barge-in engine & spoken-entity capture (`banglatau/duplex/`, 40 tasks in `eval/v8.0-duplex`) + regional dialect/acoustic profiles (`banglatau/realism/dialects.py`, `docs/dialects.md`).
- **`v7.0` (`BanglaTau-Terminal & Ops`, `C11`):** Added isolated CLI/SQLite/UTF-8/PII terminal sandbox (`banglatau/terminal_env/`, 50 tasks in `eval/v7.0-terminal`).
- **`v6.0` (`BanglaTau-Web & GUI`, `C10`):** Added local ephemeral-port web portals + `axtree`/`som`/`hybrid` browser driver (`banglatau/web_env/`, 40 tasks including 8 DOM prompt-injection traps in `eval/v6.0-web`).
- **`v5.0` (`BanglaTau-Knowledge`, `C9`):** Added hybrid BM25 + Banglish Policy-RAG engine (`banglatau/kb/`, 262 structured bilingual circulars across all 8 domains), Domain 7 `civic_gov` (`NagorikSeba`, 50 tasks), and `eval/v5.0-knowledge` (92 tasks).
- **`v3.0`–`v4.0`:** Dual-control (`joint_state_hash`), `stdio` MCP server, `logistics` (`DeshCourier`, 42), `utility` (`BidyutPay`, 42), `cross_domain` (20), `eval/v3.0-safe` (42), RL Gym (`allow_eval=False`), `v4.0-vision` (30), `v4.0-voice` (20), `v4.0-chrono` (24), `v4.0-org` (20), and `live` generator.

## 2.1.0 (2026-11-29)

> **Task set:** unchanged — still taskset **v1.0** (192 frozen scenarios, identical manifest/fingerprint hashes).
> This minor release adds the local-only BanglaTau-Train pipeline; it does **not** change the v2 result JSON schema.

- **Train-only data tree** under `train/` (never enters the manifest, fingerprint or `results/`): 2560 deterministic, oracle-replayable tasks (2080 in-domain + 480 OOD across `utility_bill`, `rideshare`, `eticket`), trap share 32.4%, balanced address forms/scripts/noise. New synthetic entity ranges disjoint from frozen test entities.
- **Decontamination checker** enforced in CI (test entities, hashes, word 8-grams, char 13-grams, MinHash); report with measured counts in `train/DECONTAM_REPORT.md`.
- **SFT export** of 10240 C0–C3 trajectories with real tool results; abstract tool calls convert to a model's native chat template at training time.
- **Rejection sampling** with local `hosted_vllm/` teacher/simulator, resumable, episode-capped; **DPO** with 10240 balanced preference pairs and ten programmatic corruptions.
- **Training configs and scripts** with a lightweight `[train]` extra, assistant-only loss mask, configurable data mix, CMI curriculum, and CPU-tested standalone GRPO reward + env.
- **Novel metrics:** rule-based cross-condition action consistency (names + normalised args) in `metrics.py`, `compare` (paired bootstrap CI) and `export-summary`; address-form violation rate per condition and per user form. `ScoreResult.detail` gains an additive `tool_call_specs` key inside its existing free-form dict; top-level result schema unchanged.
- **Base model:** `Qwen/Qwen2.5-7B-Instruct`, chosen after measured tokenizer-fertility comparison; zero-shot baselines explicitly not measured (no local vLLM server).
- **CI:** `oracle --all` 192/192, `verify-taskset v1.0` OK, decontam clean, CPU tests only (`-m "not slow"`), coverage ≥ 85%.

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
