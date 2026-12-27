# BanglaTau 2.0 — 5-Phase Architecture Audit & Execution Status

## Phase 1: Repository & Architecture Audit (`COMPLETE`)
- **Core Package (`banglatau/`):** Modular Python 3.10–3.13 package with `runner.py` (duplicate-call loop guard), `telemetry.py` (JSONL exporter), `privacy.py` (BD phone/PIN/API-key redactor), `a2a_handoff.py`, `memory.py`, `redteam.py`, `realism/dialects.py`, and `realism/normalizer.py`.
- **Oracle & Domains:** `864 / 864` deterministic oracle tasks passing across `17` domains (`v1.0` 192-task core remains immutable).
- **CI & Automation:** `ruff check .` clean, `pytest` passing, daily `auto-update.yml` workflow active.

## Phase 2: Evidence Engine & Real-Model Execution (`READY`)
- **Resumable Matrix Runner:** `scripts/run_benchmark_matrix.py` (`--preflight`, `--resume`, `--aggregate` with explicit `PENDING` for unmeasured cells).
- **Local Pilot:** `scripts/run_local_pilot.sh` (`ollama/qwen3.5:9b` verified on `mfs` `C0`/`C2`).
- **Blocker for Full Matrix:** Export `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, and `OPENAI_API_KEY` to populate `results/matrix_summary.json`.

## Phase 3: HumanLab & Evaluation Validation (`READY`)
- **Turnkey Kit:** `eval/human/ANNOTATOR_GUIDE_BN_EN.md`, `eval/human/sheets/annotator_1..3.csv` (192 tasks each), and `eval/human/prepare_and_merge_reviews.py` (Cohen's $\kappa$, Fleiss' $\kappa$, Krippendorff's $\alpha$, Judge Macro-F1).
- **Blocker:** Awaiting 576 genuine native Bengali human labels (`192 × 3`).

## Phase 4: Arena & Model Comparison (`READY`)
- **Leaderboard:** `uv run banglatau leaderboard build` generates `results/LEADERBOARD.md` and `leaderboard/data/banglatau-data.json`.
- **Arena:** Bradley-Terry / Elo ratings in `banglatau/arena.py` (`Honest Empty State` until real ballots land).

## Phase 5: Failure Intelligence & Observatory (`LIVE`)
- **Causal Attribution:** `banglatau diagnose --run <file>.json` (`banglatau/verify/causal.py`).
- **Vercel Observatory:** Live at `https://bangla-tau-seo-3114.vercel.app/` (`/demo`, `/matrix`, `/human-eval`) with unified `#FAF8F4` cream theme and `OrbitalAccent` animations.
