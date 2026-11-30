# BanglaTau 30-Day Execution Progress

- **Start Date**: 2026-11-30
- **Current Day / Phase**: Week 1 (Milestone 1) — 336-task expansion, sim-drift un-quarantine, `banglish-normalizer` ablation support
- **Local Model**: `ollama_chat/qwen3.5:9b` (Ollama v0.40.19, MLX runner)
- **API Budget**: `$0` (strict `--budget 0` tripwire; no cloud keys present in env)
- **Cumulative Spend**: `$0.00`
- **Locked User Simulator**: `ollama_chat/qwen3.5:9b` (pilot), `mock/user` (reference smoke)

## Week 1 Milestone (2026-11-30)

- **Dataset expanded to 336 oracle-verified tasks** (+96): 24 *Adversarial Policy & Typo-Heavy C3+* tasks per domain — OTP/PIN-bypass and fee-waiver pressure traps, ineligible-refund/refusal probes, phonetic Banglish with typos (*"vai amar tk kaita nise bt msg aseni"*), Sylheti/Chattogram phrasing, mixed Bangla–ASCII numerals (`৫০০ tk`, `1000 taka`, `০১৭...`). Manifest re-frozen; `verify-taskset v2.0 → ok`, oracle **336/336**.
- **Sim-drift root cause fixed:** `prompt_constraints` script + address-form rules are now highest-priority with negative constraints, and Banglish spelling examples no longer leak into Bangla/mixed profiles. Fresh-cache `seed 1` re-runs under the new fingerprint are **valid for all 3 former quarantine cells** (mfs C3, fcommerce C1, fcommerce C3; compliance 1.0 each) — the pilot matrix is now **16/16 cells valid**.
- **`banglish-normalizer` ablation:** `--normalize-banglish` on `run`/`run-suite`; optional git-URL extra (`banglatau[normalizer]`) with deterministic built-in fallback; `normalize_banglish` recorded in result JSONs, episodes, and web export; per-episode `final_db_hash` exported for trajectory diffing.
- **Web data pipeline verified end-to-end:** `export-web` now skips `results/invalid/` quarantined artifacts and syncs `web/public/data/banglatau-data.json`. Dev server check: `/` 200, `/data/banglatau-data.json` 200 (225 KB), no empty-state crash. Static `npm run build` ✅.
- Verification: oracle 336/336 · pytest 323 passed · mypy clean · ruff clean · web build clean.

## What Got Done (Day 1 flagship sprint)

- Fixed `banglatau --help` argparse crash (unescaped `%` in `compare` help text).
- **Phase 2 — dataset expansion:** 48 new "Bangla Dialect & Cultural Trap" tasks appended
  (12/domain: Sylheti/Chattogram/Dhakaiya phrasing, ASR/voice-typo noise, emotional + fee/policy
  traps, আপনি-register fidelity). Original 192 tasks are **byte-identical** to v1.0 (verified by
  diff vs `HEAD`). New: `scripts/gen_dialect_tasks.py` (append-only, idempotent, replay-verified).
- Lexicon extended: +17 genuine regional-dialect & ASR entries (`banglatau/realism/lexicon.py`),
  total accepted spellings now **1,032**; realism/CMI tests pass.
- Frozen **taskset v2.0** manifest (`banglatau/tasksets/v2.0/manifest.json`): 240 tasks
  (mfs 72 / fcommerce 66 / bank 55 / telecom 47), balanced splits, 0 duplicates,
  `verify-taskset v2.0 → ok: true`. v1.0 frozen artifacts untouched.
- Version pins migrated v1.0→v2.0: runner provenance, leaderboard defaults, `export-hf`,
  `verify-taskset` CLI default, tests, CI (`ci.yml`).
- `banglatau export-web` CLI (`banglatau/webexport.py`): compiles real `results/` into
  `web/public/data/banglatau-data.json` with explicit nulls for unrun cells + capped real
  trajectories for replay.
- **Phase 3 — Web Arena:** Next.js (App Router + TS + Tailwind, static export) in `web/`:
  filterable leaderboard, C0→C3 degradation + failure taxonomy, trajectory replay player,
  BYO-endpoint playground (client-side only) + copyable CLI/GHA/Colab recipes. `npm run build` ✅.
- Added `.github/workflows/banglatau-eval.yml` (budget-capped, reusable via `workflow_call`)
  and `notebooks/banglatau_colab.ipynb` (13 cells, free smoke + optional real-model cells).
- **Phase 4 — docs:** README quickstart (zero-key oracle + Ollama), verified counts, Web Arena
  instructions; `docs/launch-kit.md` (blog outline + social copy grounded in measured facts).
- **Doctor** (agent+user = `ollama_chat/qwen3.5:9b`, mfs C2): **valid** — 1 tool call,
  0 empty turns, simulator compliance 1.0, ~72 s/task.
- Tests: **296 passed** (incl. fixed pre-existing `test_write_leaderboard` empty-state assert).

## Next Up

1. Scale the sweep: `--limit 10` per domain (all `--budget 0`), then full-domain runs
   (240 tasks × C0–C3 ≈ 960 episodes; run in scheduled chunks).
2. Decide the reference user sim from re-sweep compliance data
   (`docs/decision-reference-user.md` criteria) — candidates: keep qwen3.5:9b
   (compliant in mfs C0/C1/C2 and bank C0/C2/C3) or upgrade the user sim only.
3. Re-run `uv run banglatau export-web` + rebuild `web/` after each sweep chunk.
4. Publish static arena to GitHub Pages — `.github/workflows/deploy-web-arena.yml`
   handles base path + data regen; just push to main.
5. Investigate `missing_output` dominance: are the required outputs fair, or is the
   9B agent under-informing? Sample 5 failing transcripts and tag causes.

## Decisions

- v2.0 is the flagship taskset; v1.0 stays frozen and untouched (historical provenance).
- Dialect batch is append-only via a dedicated generator — never re-run the v1 template
  generators (tasks.jsonl was hand-curated after generation; ids have gaps).
- Pilot scope = `--limit 3` × C0–C3 × trials 1 (time-bounded; full sweeps resume later).
- Web keys policy: playground is client-side only; no key ever touches a server we run.
- **C0 simulator fix (post-pilot):** `prompt_constraints` for `script="english"` now
  forces English-only output and no longer injects তুই/তুমি/আপনি (root cause of the
  measured C0 non-compliance: Bangla persona + Bangla address-form line outvoted the
  single English sentence for a 9B model). This changed `condition_fingerprint_sha256`
  (`7ab8c965…` → `a06efb95…`), so the v2.0 manifest was regenerated (same 240 tasks,
  same domain hashes). Committed mfs pilot results carry the old fingerprint; their
  C1–C3 prompt text is byte-identical before/after the fix, so those numbers stay
  valid. C0 must be re-measured under the new fingerprint.

## Open Questions

- Pin official `reference_user_spec` for leaderboard runs — deferred with explicit
  criteria; see `docs/decision-reference-user.md` (candidate qwen3.5:9b failed the
  C0 audition; re-decide after the re-sweep).
- Whether to add `thinking_mode` CLI flag for Ollama agents (currently hardcoded "off").

## Results Log

| Path | Model | Domain | Condition | Valid/Invalid | Reason |
|---|---|---|---|---|---|
| `results/invalid/test-mfs-c2-ollama.json` | `ollama_chat/qwen3.5:9b` | `mfs` | `C2` | Invalid | Pre-fix harness run: simulator role inversion, 0 tool calls |
| `results/week1-mfs-c2-limit3.json` | `ollama_chat/qwen3.5:9b` | `mfs` | `C2` | Valid | Post-fix harness, n=3: pass^1 0.0, fidelity 57.9/52.6/100, failures: missing_output×2, wrong_language×1, wrong_args×1 |
| `results/invalid/qwen35-mfs-c0-sim-noncompliant.json` | `ollama_chat/qwen3.5:9b` | `mfs` | `C0` | Invalid | User sim broke English profile (compliance 0.0) in all 3 episodes; excluded, kept as provenance |
| `results/invalid/qwen35-mfs-c0-fewshot-attempt1-noncompliant.json` | `ollama_chat/qwen3.5:9b` | `mfs` | `C0` | Detector false-positive | User turns were fully English, but `_has_banglish_marker` classified "…amount in taka" turns as banglish → compliance 0.167. Root cause: currency words counted as Banglish markers. Fixed in `71e0937`; turns are actually compliant. |
| `results/invalid/qwen35-mfs-c{1,2,3}-superseded-fingerprint.json` | `ollama_chat/qwen3.5:9b` | `mfs` | `C1–C3` | Superseded | Real measurements (pass^1 0.0 in all; fidelity C1 100/50.0/100, C2 0/8.8/100, C3 100/31.3/100) recorded under superseded fingerprint `7ab8c965…`; provenance gate rejects vs current manifest `a06efb95…`. Re-running under new fingerprint. |
| `results/invalid/bank-c1-partial-superseded-fingerprint.json` | `ollama_chat/qwen3.5:9b` | `bank` | `C1` | Superseded | Partial suite run killed at fingerprint switch; same provenance reason. |
| mfs+bank × C0–C3 re-sweep | `ollama_chat/qwen3.5:9b` | `mfs`,`bank` | `C0–C3` | 6 valid, 2 rejected | **mfs C0 pass^1 0.333** (first passing cell); mfs C1/C2, bank C0/C2/C3 pass^1 0.0; mfs C3 (0.60) & bank C1 (0.58) rejected: simulator drift → `results/invalid/qwen35-sweep-sim-noncompliant.reason.txt`. Leaderboard: 7 provenance-valid rows. |
