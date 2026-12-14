# BanglaTau Roadmap: v21 → v100

> **Current Version:** `v21.0.0` (Observatory + Frozen 192-task Core)  
> **Target:** `v100.0.0` (Full Sovereign Bangla/South-Asian Agentic Evaluation & Model Suite)

---

## Live Status Tracker

| Milestone | Scope | Status |
|---|---|---|
| **v21** | Frozen 192-task core (`mfs`, `fcommerce`, `bank`, `telecom`), Observatory UI, CI/Oracle | `DONE` |
| **v22** | Turnkey Human Validation (`eval/human/`), Matrix Runner (`scripts/run_benchmark_matrix.py`), Web Corpus (`prepare_web_corpus.py`), `/demo`, `/matrix`, `/human-eval` | `DONE` |
| **v23** | Colab T4 SFT + DPO model training (`BanglaTau-7B`), 200k web corpus (`general_bangla_200k.jsonl` generated), 5 regional dialects (`dialects.py` + tests) | `IN_PROGRESS` |
| **v24** | Full `10 Models × C0–C3 × k=4` benchmark run + populated `/matrix` | `PLANNED` |
| **v25** | 3-annotator Bengali human validation + judge calibration report | `PLANNED` |
| **v26–v35** | Promote OOD domains (`utility_bill`, `rideshare`, `eticket`) to core eval | `PLANNED` |
| **v36–v50** | New domains: `telemed`, `agrifin`, `gov_services`, `edtech` | `PLANNED` |
| **v51–v70** | Voice/ASR + Multimodal Bangla agent benchmarks (Chittagonian, Sylheti, Rajshahi dialects) | `PLANNED` |
| **v71–v90** | Multi-agent A2A, long-horizon memory, & adversarial red-teaming suites | `PLANNED` |
| **v91–v100** | BanglaTau v100 Sovereign Release: public leaderboard, open weights, & paper | `PLANNED` |
