# Versioning and the `v1.1` freeze

BanglaTau separates **task versions** from **package versions**.

- A task version (`v1.0`, `v1.1`, `v10.0-1000`, ...) freezes the benchmark
  content: task text, databases, policies, tools, expected actions, required
  outputs, and forbidden actions.
- The package version (`21.0.0`, ...) covers the runner, scorer, simulator,
  CLI, and documentation.

`v1.0` is immutable. Do not edit any file whose hash is listed in
`banglatau/tasksets/v1.0/manifest.json` or `eval/v1.0/SHA256SUMS.txt`. A fix
that changes task content ships as `v1.1`.

## When `v1.1` is required

Create `v1.1` when any of the following changes:

- task instructions, persona, known facts, script, address form, or noise;
- database rows, policy text, or tool schemas;
- expected actions, required outputs, forbidden actions, or final DB hash;
- the set of tasks in the four-domain core.

Changing the runner, scorer, simulator prompt, logging, or docs does **not**
require a new task version, but the change must be recorded in `CHANGELOG.md`
and every result records the package version that produced it.

## Freeze procedure (after the pilot review)

1. Finish all task-content fixes found by the pilot and human review.
2. Run the full verification suite:
   ```bash
   uv run banglatau oracle --all
   uv run banglatau verify-taskset v1.0
   uv run python scripts/check_blocklist.py
   uv run python scripts/train/decontam.py --report train/DECONTAM_REPORT.md
   uv run pytest -m "not slow"
   ```
3. Build `v1.1` from the current four-domain core without touching `v1.0`.
   The build must record the SHA-256 of every benchmark-defining file,
   per-domain counts, splits, and the condition fingerprint.
4. Write `eval/v1.1/SHA256SUMS.txt` and add `v1.1` to the release-sync checks.
5. Compare `v1.0` and `v1.1` file hashes. Report every changed file in
   `CHANGELOG.md` and in the release notes.
6. Update the runner's default launch taskset to `v1.1` only after the freeze
   commit is merged and the manifest verifies on a clean checkout.
7. Never rewrite `v1.0`. If `v1.1` itself needs a fix, publish `v1.1.1` or
   `v1.2`.

## Contamination controls

The public canary string (``banglatau/defaults.py``) is scanned in assistant
output of every result file; a hit fails the release check. The sealed
holdout commitment in ``eval/hidden/commitment.json`` is published before
model selection; the split and salt stay private until the release.

## Result provenance

Every result file must record:

- `taskset_version` and `manifest_sha256`;
- `banglatau_version` and `condition_fingerprint_sha256`;
- `agent_model`, `user_model`, `user_model_source`, and `user_model_pinned`;
- `sandbox_mode`, `in_sandbox_container`, and `host_execution_opt_in`
  (host-opt-in results are rejected by the leaderboard);
- `simulator_fact_repairs` and `simulator_fact_compliance`;
- token usage, cost, and wall-clock time.

A result without these fields is not launch evidence.
