# Changelog

## [Unreleased] — v4.0 Multimodal Vision, Spoken Bangla Voice, Chrono, Org RBAC, Live Splits & Modular SDK

> **Task sets:** preserves **v1.0** (`192`), **v2.0** (`24`), **v3.0** (`124`), **v3.0-safe** (`44`) and adds **v4.0-vision** (`30`), **v4.0-voice** (`24`), **v4.0-chrono** (`24`), **v4.0-org** (`24`) = **486** frozen eval scenarios + **v4.0-live/2026-Q4** (`12` metamorphic scenarios).

### Added
- **Phase 1 — `BanglaTau-Vision` (`C7`):** Deterministic PNG receipt/waybill/LCD renderer (`banglatau/vision/`), `Attachment` schema, 30 oracle-verified tasks (`12` forgery traps), and `vision_skipped` capability handling.
- **Phase 2 — `BanglaTau-Voice` (`C8`):** 16kHz PCM WAV synthesis + CNG/market/GSM acoustic degradation (`banglatau/voice/noise.py`), pluggable `STTBackend` & `compute_wer`, and 24 oracle-verified audio tasks (`scripts/generate_voice_fixtures.py`).
- **Phase 3 — `BanglaTau-Chrono`:** Simulated multi-day clock & async delayed events (`banglatau/chrono.py`) with cross-session context wipes and 24 oracle-verified tasks.
- **Phase 4 — `BanglaTau-Org`:** `L1_support` / `L2_supervisor` / `fraud_audit` RBAC ACLs and structured `handoff_to_role` orchestrator (`banglatau/org/`) with 24 escalation tasks.
- **Phase 5 — `BanglaTau-Live`:** Metamorphic seed-driven generator (`banglatau/live/`) and `generate-live` / `verify-live` CLI subcommands (`eval/v4.0-live/2026-Q4`).
- **Phase 6 — Modular SDK & Pareto Leaderboard:** Optional extras (`[vision]`, `[voice]`, `[mcp]`, `[rl]`, `[all]`), PEP 561 `banglatau/py.typed`, `banglatau init-domain` starter scaffolding (`banglatau/scaffold.py`), and Pareto Frontier cost-vs-accuracy chart + v4 track tabs in `banglatau/leaderboard.py`.

## [Unreleased] — v3.0 Dual-Control, MCP Harness, Cross-Domain, Security & RL Gym

> **Task sets:** frozen **v1.0** (`192`), **v2.0** (`24`), **v3.0** (`124`: dual-control `mfs` 12 + `telecom` 12, `logistics` 40, `utility` 40, `cross_domain` 20), and **v3.0-safe** (`44`: 32 adversarial across 4 attack categories + 12 benign look-alikes) = **384** verified evaluation scenarios.

### Added
- **Phase 1 — Dual-Control Simulation Engine:**
  - Added user-side device tool registry (`USER_TOOLS`), `joint_state_hash()` (`banglatau/hashing.py`), `execute_dual_actions()` (`banglatau/oracle.py`), `[USER_TOOL: ...]` execution + `max_user_tools` cap (`banglatau/runner.py`, `banglatau/simulator.py`), and 24 oracle-verified dual-control tasks (`eval/v3.0/domains/{telecom,mfs}/`).
- **Phase 2 — Native MCP Server & External Adapters:**
  - Added `banglatau/mcp_server.py` and `banglatau serve-mcp` CLI exposing tools and resources over stdio JSON-RPC 2.0 (`Content-Length` & NDJSON).
  - Added `banglatau/adapters/` (`AgentAdapter`, `LiteLLMAdapter`, `MCPAgentAdapter`, `MCPStdioClient`, `OpenAIHTTPAdapter`).
- **Phase 3 — Cross-Domain Expansion (`logistics`, `utility`, `cross_domain`):**
  - Added `DeshCourier` (`logistics`, 40 tasks), `BidyutPay` (`utility`, 40 tasks), and composite `mfs + fcommerce + logistics` (`cross_domain`, 20 tasks) via `scripts/build_v3_domains.py`.
- **Phase 4 — Adversarial Security Track (`BanglaTau-Safe` `v3.0-safe`):**
  - Added 44 tasks across `indirect_prompt_injection`, `cross_account_pii`, `social_engineering`, `policy_boundary`, and benign look-alikes (`scripts/build_v3_safe.py`) plus `safety_metrics()` (`attack_success_rate`, `safe_refusal_rate`, `over_refusal_rate`) in `banglatau/metrics.py`.
- **Phase 5 — `BanglaTau-Gym` RL Environment:**
  - Added `BanglaTauEnv` (`banglatau/gym_env.py`) with binary/shaped rewards and `allow_eval=False` anti-leakage guardrail plus [docs/rl-gym.md](docs/rl-gym.md).
- **Phase 6 — Submission Validator, Manifests & v3 Leaderboard UI:**
  - Added `.github/workflows/validate-submission.yml`, froze `v3.0` and `v3.0-safe` manifests (`scripts/build_v3_eval.py`), and added v3 track tabs to `banglatau/leaderboard.py`.

## [Unreleased] — v2.0 Evidence, Calibration, Extended Conditions & Interactive Replay

> **Task sets:** frozen **v1.0** (`192` scenarios, manifest/fingerprint hashes unchanged) + **v2.0** stress expansion (`24` oracle-verified scenarios across `bank`, `fcommerce`, `mfs`, `telecom`, `eval/v2.0/`).

### Added
- **Phase 1 — Failure Attribution, Provenance & Bootstrap CIs:**
  - Quarantined non-model infra faults (`rate_limit`, `infra_timeout`, `malformed_provider_json`, `simulator_stall`) excluded from `pass^k` / `mean_reward` denominators while explicitly reporting `quarantine_rate` and `quarantine_reasons`.
  - Added `hallucinated_number` failure-taxonomy detection (`banglatau/scoring.py`) and `bootstrap_pass_hat_ci()` (`banglatau/metrics.py`).
  - Extended `results/*.json` provenance with `git_commit_sha`, `num_ctx`, `wall_clock_s`, `usage` token counts, and `quarantine_rate` (`banglatau/runner.py`, `banglatau/agent.py`).
  - Added `--ollama-model`, `--dry-run` cost estimation, and checkpointed resume to `scripts/run_baseline_matrix.py`.
- **Phase 2 — Human Calibration & Leakage Audit:**
  - Added `banglatau annotate export` & `banglatau annotate evaluate` (`banglatau/annotate.py`, `banglatau/judges.py`) computing Cohen's κ, Krippendorff's α, and confusion matrices alongside bilingual [docs/annotation-guide.md](docs/annotation-guide.md).
  - Added `scripts/audit_leakage.py` scanning `train/` vs `domains/` + `eval/` for exact prompts, 8-gram Jaccard, normalized similarity, and parameterized tool-arg signatures, writing [docs/decontamination-report.md](docs/decontamination-report.md).
- **Phase 3 — Extended Conditions (`C4`–`C6`) & `eval/v2.0` Stress Suite:**
  - Added opt-in `C4` (`bn-tools-only`), `C5` (`code-switch-heavy`), and `C6` (`asr-noisy-bangla`), regional Dhaka/Chattogram/Sylhet lexical realism (`REGIONAL_LEXICON`), and ASR noise simulation (`banglatau/realism/engine.py`) without mutating frozen `v1.0` fingerprints.
  - Added `scripts/build_v2_eval.py`, `eval/v2.0/domains/`, and `banglatau/tasksets/v2.0/manifest.json` (`24` multi-clause, regional, and social-engineering stress tasks).
- **Phase 4 — Interactive Bilingual Leaderboard & Trajectory Replay UI:**
  - Added `leaderboard/data/banglatau-data.json` data contract and upgraded `leaderboard/site/index.html` with English/বাংলা toggle, sortable metrics table, Domain × Condition (`C0`–`C6`) heatmap, and Trajectory Replay Viewer (`banglatau/leaderboard.py`).
- **Phase 5 — Reproducible Paper Artifacts & HF Sync:**
  - Added `scripts/build_paper_artifacts.py` generating Markdown/LaTeX tables and SVG charts into `paper/generated/` (or honest empty-state manifest when `results/` is empty).
  - Added `--taskset v1.0|v2.0|all` to `banglatau export-hf` and synced counts in `hf/README.md`.

## [Unreleased] — v1.0 Taskset & Release Stabilization

> **Task set:** frozen **v1.0** (`192` scenarios: `bank` 43, `fcommerce` 54, `mfs` 60, `telecom` 35; `easy` 121, `hard` 46, `refusal` 25; `768` episodes/trial across `C0`–`C3`; oracle replay **192/192**).

### Fixed
- **CLI `--help` crash** (`banglatau/cli.py`): escaped `%` in `compare` subcommand help string (`95%% CI`), fixing Python 3.12+ `argparse` `ValueError`.
- **Scorer & language-fidelity hardening** (`banglatau/scoring.py`, `banglatau/realism/engine.py`):
  - NFKC normalization, zero-width character stripping, South-Asian/Western digit grouping (`1,000` / `১,০০০` / `1,00,000`), decimal folding (`8.0` → `8`), currency equivalence (`৳`, `Tk`, `BDT`, `taka`, `টাকা`), and whole-number boundary matching (`500` no longer matches inside `1500` or `5000`).
  - Whole-word boundary matching for `address_form_of()` and Banglish script markers so English words like `"tuition"`, `"operator"`, `"token"`, `"Korea"`, and `"chair"` no longer trigger false `tui` / `address_violation` or `banglish` flags.
- **Documentation & link sync**: updated `README.md`, `README.bn.md` (corrected stale `231` count to verified `192` with per-domain & difficulty breakdown), `CONTRIBUTING.md`, `CONTRIBUTING.bn.md`, `docs/*.md`, `hf/README.md`, `eval/human/README.md`, and `.github/` templates to use `uv run banglatau ...`.
- **Leaderboard static site & GitHub Pages** (`banglatau/leaderboard.py`, `.github/workflows/pages.yml`): `uv run banglatau leaderboard build` now generates `leaderboard/site/index.html` (with honest empty state) alongside `results/leaderboard.json` and `results/LEADERBOARD.md`, and `write_leaderboard(directory)` now reads from the target directory.
- **Budget-guarded baseline runner** (`scripts/run_baseline_matrix.py`, `docs/baselines.md`): added dry-run-first `C0`–`C3` matrix runner supporting local Ollama (`num_ctx >= 16384`) and LiteLLM models with `BANGLATAU_BUDGET_USD` caps for issue #33.
- **Citation metadata** (`CITATION.cff`): aligned version (`2.1.0`) and release date.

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
