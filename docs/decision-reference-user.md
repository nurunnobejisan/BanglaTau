# Decision: reference user simulator — deferred with criteria

**Status:** OPEN (deferred until the mfs+bank C0–C3 re-sweep completes)
**Affects:** `simulator_defaults.reference_user_spec` in `banglatau/tasksets/v2.0/manifest.json` (currently `null`)

## Context

The manifest's `reference_user_spec` field pins the *official* user simulator for
leaderboard-eligible runs (`null` = not pinned yet; `mock/user` is never
leaderboard-eligible). Each run file already records `agent_model`,
`user_model` and `agent_model_digest`, so nothing is ambiguous about how a
given score was produced — the pin is about **which configuration future
reference rows must use**.

## Why not pin now

1. **The pilot candidate failed its own audition.** `ollama_chat/qwen3.5:9b`
   (digest `d63f830f…`, Ollama v0.40.19 MLX) was the pilot user simulator. Under
   C0 it broke the English-user profile in all 3 episodes (compliance 0.0) —
   measured, in `results/invalid/qwen35-mfs-c0-sim-noncompliant.json`. A model
   that cannot hold a C0 persona must not become the reference standard.
2. **The C0 simulator-prompt fix is unvalidated until the re-sweep lands.** If
   the fixed English-only prompt restores compliance, qwen3.5:9b becomes a
   viable pin; if not, the reference sim needs a stronger local model, which is
   a different decision.
3. **Pinning mutates the manifest** (`manifest_sha256`), which invalidates all
   in-flight runs under the strict provenance gate. Pin once, after the evidence
   is in — not twice.

## Criteria for pinning (check when the re-sweep completes)

- [ ] Candidate user simulator holds `simulator_compliance ≥ 0.9` in **every**
      condition C0–C3 across the mfs and bank pilots (≥ 6 episodes each).
- [ ] `simulator_noncompliant` is never set in a valid run using the candidate.
- [ ] Episode wall-clock cost is acceptable for CI (target < 10 min/episode on
      the reference hardware; record hardware + Ollama version in the note).
- [ ] Model digest is recorded here and in the manifest note for reproducibility.

## Interim policy (in force until pinned)

- Any submitted run may use any user simulator, as long as the run file records
  it (it always does) and `simulator_compliance ≥ 0.9` with
  `simulator_noncompliant = false`.
- Rows from different user sims are **never** compared as "the same benchmark
  cell"; the leaderboard shows the user sim in its own column so mixing is
  visible, and `compare` output labels user_model per row.
- The zero-cost reference *candidate* remains `ollama_chat/qwen3.5:9b`
  (agent and user), digest `d63f830f28d515fefea546f213fca7a75e9dd5176ef51a6deabc952d1c99a911`.

## How to execute the pin (when criteria pass)

1. Set `reference_user_spec` in `build_manifest` (`banglatau/tasksets.py`) and
   regenerate **only** the v2.0 manifest (v1.0 stays frozen):
   `uv run python -c "from banglatau.tasksets import build_manifest; ..."` —
   mirroring the snippet in `PROGRESS.md`.
2. Verify no uncommitted run files reference the old manifest sha
   (`results/*.json` with `taskset_version == "v2.0"` must be re-run or
   quarantined to `results/invalid/` with a reason file).
3. `uv run banglatau verify-taskset v2.0` → `ok: true`; full `pytest`.
4. Update this file: Status → PINNED, with the chosen spec + digest.
