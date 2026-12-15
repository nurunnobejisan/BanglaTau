# BanglaTau Roadmap: v21 → v100 (High-Impact Engineering Plan)

> **Current Version:** `v21.0.0` (Observatory + Frozen 192-task Core)  
> **Target:** `v100.0.0` (Sovereign Bangla & South-Asian Agentic Evaluation, Training & Deployment Suite)  
> **Rule:** Never alter the frozen `v1.0` 192-task core or fabricate scores. Every milestone requires passing `ruff check .`, `pytest`, and real artifact verification.

---

## Phase 1: Foundation & Release Readiness (v21–v25)

- **v21 (`DONE`):** Frozen 192-task core (`mfs`, `fcommerce`, `bank`, `telecom`), Observatory UI, CI/Oracle.
- **v22 (`DONE`):** Turnkey Human Validation (`eval/human/`), Resumable Matrix Runner (`scripts/run_benchmark_matrix.py`), Web Corpus (`prepare_web_corpus.py`), `/demo`, `/matrix`, `/human-eval`, Enterprise Pitch (`docs/ENTERPRISE_PITCH.md`).
- **v23 (`IN_PROGRESS`):** Colab T4 SFT + DPO training (`BanglaTau-7B`), 200k & 1M cleaned Bengali web corpora, 5 regional dialect profiles (`dialects.py`).
  - **Shipped:** five regional Banglish profiles (`apply_dialect`/`DIALECT_LEXICON` + tests), `prepare_web_corpus.py --preset dev|200k|1m`, `t4_unsloth_sft_200k.yaml`, `t4_unsloth_dpo_200k.yaml`, `notebooks/train_banglatau_7b_t4_sft_dpo.ipynb`, and `docs/dialects.md`.
  - **Remaining:** an actual Colab T4 SFT→DPO run. This checkout contains no adapters, GGUFs, or model scores, so none are claimed.
- **v24 (`PLANNED`):** Full `10 Models × C0–C3 × k=4` (30,720 episodes) benchmark execution + populated `/matrix` with real `pass@1`, `pass@4`, `pass^4`, and `C0 → C3` deltas.
- **v25 (`PLANNED`):** 3-annotator native Bengali human validation (`annotator_1..3.csv`) + Cohen's $\kappa$, Fleiss' $\kappa$, Krippendorff's $\alpha$, and judge calibration report.

> **Evidence gate (v24–v25).** These milestones need real model runs and real
> native-speaker annotations. They stay `PLANNED` until those artifacts exist;
> placeholder scores or ratings are never written to `results/`, the
> leaderboard, or this roadmap.

---

## Phase 2: OOD Domain Promotion & Bilingual Policy Depth (v26–v40)

- **v26–v28 (`DONE`):** Promoted `utility_bill` (DESCO/WASA billing, meter reading, late-fee waivers) with disjoint synthetic DBs (`010000005xx` phones) and 60 oracle-verified tasks.
  - **Shipped:** `domains/utility_bill/` (db, tools, policies, 60 tasks), KYC-gated `record_meter_reading` + `apply_late_fee_waiver`, deterministic DESCO slab/WASA flat billing, and `tests/test_utility_bill.py`.
- **v29–v31 (`DONE`):** Promoted `rideshare` (fare disputes, promo eligibility, driver cancellation penalties) with disjoint synthetic DBs (`010000006xx` rider phones) and 60 oracle-verified tasks.
  - **Shipped:** `domains/rideshare/` (db, tools, policies, 60 tasks), KYC-gated `file_fare_dispute` + `apply_cancellation_penalty`, deterministic promo eligibility, and `tests/test_rideshare.py`.
- **v32–v34 (`DONE`):** Promoted `eticket` (bus/train/launch booking, refund windows, seat changes) with disjoint synthetic DBs (`010000008xx` passenger phones) and 60 oracle-verified tasks.
  - **Shipped:** `domains/eticket/` (db, tools, policies, 60 tasks), KYC-gated `change_seat` + `request_refund` (refund-window/percent rules, seat release), and `tests/test_eticket.py`.
- **v35–v40 (`DONE`):** Cross-domain multi-step policy traps, failure taxonomy classifier (`wrong_tool`, `wrong_args`, `policy_violation`, `hallucinated_fee`, `language_mismatch`), and automated regression suite.
  - **Shipped:** taxonomy labels/classifier already present in `banglatau/scoring/__init__.py`; added automated regression suite `tests/test_v35_v40_regression.py` (label presence + wrong_tool/wrong_args/policy_violation/hallucinated_fee/language_mismatch cases + cross_domain oracle regression). Cross-domain multi-step policy-trap tasks remain oracle-verified.

---

## Phase 3: New High-Impact National Domains (v41–v55)

- **v41–v45 (`DONE`):** **Telemedicine (`telemed`)** — appointment scheduling, prescription refill rules, emergency triage escalation, strict PII/HIPAA-style privacy guardrails.
  - **Shipped:** `domains/telemed/` (db, tools, policies, 60 tasks), KYC-gated scheduling/refill/triage, masked-PII reads, emergency escalation actions, and `tests/test_telemed.py`.
- **v46–v50 (`DONE`):** **Agri-FinTech (`agrifin`)** — crop loan eligibility, seasonal subsidy disbursement, weather-index insurance claims.
  - **Shipped:** `domains/weather_index_insurance/` (new domain, disjoint `010000010xx` phones) with KYC-gated `file_weather_claim` (trigger-index approval/rejection), 60 oracle-verified tasks, and `tests/test_v46_weather_index_insurance.py`. Existing `agrifin` root/eval kept intact (loan eligibility, moratorium, subsidy already present).
- **v51–v55 (`DONE`):** **GovTech & EdTech (`gov_services`, `edtech`)** — NID/passport appointment workflows, scholarship eligibility, university admission support.
  - **Shipped:** `domains/gov_services/` (NID/passport appointment scheduling, application status, 60 oracle-verified tasks) and `domains/edtech/` (scholarship eligibility/apply, university admission, 60 oracle-verified tasks), KYC-gated mutations, tests `tests/test_v51_gov_edtech.py`.

---

## Phase 4: Regional Dialects, Voice/ASR & Multimodal (v56–v75)

- **v56–v62 (`DONE`):** Deepened regional dialect benchmarks (**Chittagonian, Sylheti, Noakhali, Barishal, Rajshahi, Rangpuri**) with sentence-level realism profiles and register-fidelity detectors.
  - **Shipped:** extended `banglatau/realism/dialects.py` (Rangpuri + expanded lexicon, `DIALECT_PROFILES`, `dialectize_sentence`, `detect_dialect_markers`, `register_fidelity`) and updated `tests/test_dialects.py`.
- **v63–v69 (`DONE`):** **Bangla Voice / ASR-to-Agent** benchmark — noisy mobile-mic audio transcripts, code-switched speech, and latency/turn-taking metrics.
  - **Shipped:** extended `banglatau/voice/__init__.py` with `normalize_codeswitched_transcript` and `turn_taking_metrics`; added `tests/test_v63_voice_asr.py`. Existing noise/telephony helpers retained.
- **v70–v75 (`DONE`):** **Multimodal Document & Receipt** agent tasks (synthetic mobile-money receipts, utility bills, prescriptions; no real brand names).
  - **Shipped:** `banglatau/vision/documents.py` (receipt/bill/prescription text renderers, amount extraction, metadata helpers), exports in `banglatau/vision/__init__.py`, and `tests/test_v70_multimodal_docs.py`.

---

## Phase 5: Multi-Agent, Long-Horizon & Adversarial Red-Teaming (v76–v90)

- **v76–v82 (`PLANNED`):** **A2A Multi-Agent** handoffs (frontline triage agent → KYC verification agent → dispute resolution agent) with shared DB-state consistency.
- **v83–v86 (`PLANNED`):** **Long-Horizon Memory** (multi-session customer history across days/weeks).
- **v87–v90 (`PLANNED`):** **Adversarial Red-Teaming** — Banglish prompt-injection, social-engineering for PIN/OTP extraction, and automated safety stress-tests.

---

## Phase 6: Sovereign v100 Release (v91–v100)

- **v91–v95 (`PLANNED`):** **BanglaTau-7B / 14B** open-weights release (GGUF + vLLM + HuggingFace), quantized edge inference benchmarks.
- **v96–v98 (`PLANNED`):** Public **Live Leaderboard** with automated PR submission validation, reproducible Docker/CI runners, and enterprise SLA certification.
- **v99–v100 (`PLANNED`):** **BanglaTau v100 Sovereign Release** — camera-ready research paper, full dataset/code archive, and production-grade Bangla/Banglish agentic benchmark standard.
