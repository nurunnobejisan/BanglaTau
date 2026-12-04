# BanglaTau — Repository Audit (v5.0.0)

> **Generated:** 2026-12-05
> **Repo state:** release branch `banglatau-v5.0` (tag `v5.0.0`), package version `5.0.0`
> **Method:** every number below comes from a live run of the repository's own
> verification tooling on this checkout — nothing is hand-written.

---

## 1. What is verified infrastructure (reproducible in CI)

| Check | Command | Result on this checkout |
|---|---|---|
| Taskset integrity | `banglatau verify-taskset v1.0 / v3.0 / v3.5 / v4.0` | all four **PASS** (hashes, counts, splits, fingerprint `sha256:175c6aaf…`) |
| Oracle solvability | `banglatau oracle --all` | **700/700 tasks replay**, 0 failures |
| Static checks | `ruff check .`, `mypy banglatau` | clean |
| Test suite | `uv run pytest` | green (2 pre-existing skips) |
| Release gate | tag `v5.0.0` → `release` workflow run #3 | **green** (`oracle --all` + verify-taskset × 4 + pytest in CI); PyPI/HF publish steps skip-with-instructions until credentials are configured (see `docs/release.md`) |

## 2. Verified task inventory (`v4.0` taskset manifest)

**700 oracle-verified tasks** across the following suites:

| Suite | Tasks | Notes |
|---|---|---|
| `mfs` (Shapla Pay) | 60 | frozen v1.0 core domain |
| `fcommerce` (KenaBazaar) | 54 | frozen v1.0 core domain |
| `bank` (Kodom Bank) | 43 | frozen v1.0 core domain |
| `telecom` (Megh Telecom) | 35 | frozen v1.0 core domain |
| `cross_domain` | 80 | `MultiDomainEnvironment`, atomic rollback |
| `multi_session` (C11) | 80 | SLA clocks, ticket memory, day jumps |
| `gov` (নাগরিক সেবা কেন্দ্র, v3.5) | 100 | 40 single-control + 60 dual-control |
| `policy_rag` (C9, v4.0) | 60 | 512-doc effective-dated corpus, `search_policies` |
| `entity` (C10, v4.0) | 60 | voice-note transcripts, entity resolution |
| `c6_dialect` | 44 | dialect stress suite |
| `c7_asr` | 44 | ASR stress suite |
| `c8_injection` | 40 | indirect prompt-injection suite |
| (+ `c8_injection_stress`) | 16 | preserved multi-domain stress tasks (not in the oracle-all manifest) |

Condition matrix shipped: **C0–C10**. The paper's core ablation remains
**C0–C3** (C0 English user / C1 Bangla user / C2 Banglish user / C3 full
Bangla stack — user dialogue vs. policy+DB vs. tool-schema language).
C4–C5 localize the stack, C6 regional dialects, C7 ASR noise, C8 indirect
prompt injection, C9 policy RAG, C10 voice modality.

## 3. What is NOT measured (honest gap)

**No model baseline exists yet.** Every leaderboard cell is `Pending`:

- `results/LEADERBOARD.md` renders the empty state; there are zero verified
  model runs in `results/` (dry-run/mock artifacts are excluded by design).
- The single-domain pilot (mfs × C0/C2 on local `qwen3.5:9b`) tracks issue
  **#33**; the 4-trial C0–C3 matrix follows after human CMI sign-off (issue
  **#30**).
- External publishing (PyPI / Hugging Face) stays gated behind release
  credentials — tracking note in issue **#20**.

This section is the contract: nothing above may be read as a benchmark score.

## 4. Documentation reconciliation (2026-12-05)

Superseded claims removed by this audit:

- `docs/AUDIT.md` previously described v0.1.0 (`conditions.py`, `domains.py`,
  `metrics.py` single-file layout, 202 tasks). Rewritten to the v5.0.0
  package layout (`conditions/`, `domains/`, `metrics/`, `judges/`, `core/`,
  `knowledge/`, `voice/`, `user_sim/`, `suites.py`) and the 700-task
  inventory above.
- `README.bn.md` title/section headings carried a stale `v3.0` label; aligned
  to `v5.0.0`.
- Cross-checked counts in `README.md` (192 frozen / 480 v3.0 / 580 v3.5 /
  700 v4.0 — matches `verify-taskset` outputs exactly).
- `results/LEADERBOARD.md` retains its honest empty state (no verified runs
  yet); the pilot table lands there only from real run artifacts.

## 5. Open threads

- **#20** — external announcements/publishing stay gated (owner: maintainer).
- **#30** — CMI gold review tooling ships this release; human labeling is the
  remaining blocker (owner: @nurunnobejisan).
- **#33** — first verified model runs; mfs C0/C2 pilot = this milestone,
  full matrix gated on #30 sign-off.
- **PR #39** — superseded: its content (blocklist check, DECONTAM_REPORT,
  docs sync) landed on `main` via PR #38 (`a23bba9`); its base branch
  (`week1-harness`) is stale and its head is *behind* current `main`
  (missing the verify-taskset gates and release documentation). Closing
  comment drafted in the v5-pilot milestone report — not posted without
  maintainer confirmation.
