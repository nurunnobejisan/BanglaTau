# Release readiness

> **Verdict (2026-12-10):** `v21.0.0` is a research-suite release and is **not
> launch-ready**. The repository is being remediated against the Dec 10 review.
> Launch scope is the frozen `v1.0` core: `C0`–`C3` × 192 tasks × 4 domains.

This document is the authoritative status page. If another document disagrees
with it, this page wins until the next release sync.

## What is actually verified

| Claim | Status | Evidence |
|---|---|---|
| Root oracle replay | **verified** | `banglatau oracle --all` → 444/444 |
| `v1.0` core oracle replay | **verified** | 192/192 |
| Frozen manifests | **verified** | 28 SHA-256 manifests, `check_release_sync.py` |
| Canonical task count | **verified** | 2,871 across 12 canonical manifests |
| Conditions registered | **verified** | 25 (`C0`–`C24`) |
| Synthetic-data blocklist | **verified** | `scripts/check_blocklist.py` |
| Decontamination (train vs eval) | **verified** | `scripts/train/decontam.py`, `audit_leakage.py` |
| Real model coverage | **not verified for launch** | one 3-task Ollama smoke (pass^1 0.0, 0/3) and a 16-task local-model pilot (first 10 of 16 cells complete, pass^1 0.0 in completed cells); neither is launch evidence |
| Human naturalness/register labels | **not collected** | `eval/human/` kit only |
| Judge calibration labels | **not collected** | `eval/judge_calibration/` kit only |
| Hidden split | **commitment only** | local split + public commitment; not a fresh task set |
| Paper | **draft** | `paper/paper.md`, `paper/main.tex` |
| Host shell safety | **fixed in this pass** | fail-closed unless container/opt-in |
| Budget guard | **fixed in this pass** | default `$50` |
| Simulator pinning | **fixed in this pass** | `openai/gpt-4.1-mini` for real runs |
| Simulator fact fidelity | **fixed in this pass** | near-miss identifier repair, logged per result; `v1.0` prompt frozen |
| Pilot sample | **in progress** | 16 stratified tasks (4 per domain) in `eval/pilot/`; first 10 of 16 domain×condition cells complete (mfs, fcommerce, bank C0–C1), pipeline evidence only |

## Blockers from the review

| # | Blocker | Status | Notes |
|---|---|---|---|
| 1 | No real model evidence | **open** | pilot covers only a 16-task local-model sample; the launch matrix needs 8–12 models × C0–C3 × k=4 |
| 2 | No human validation | **open** | requires 2–3 native speakers |
| 3 | Version/count contradictions | **mostly fixed** | current tree is consistent; stale audit marked historical |
| 4 | Stale PRs #39/#43 | **closed** | both are gone; #44/#45 merged |
| 5 | Host shell/code/meta execution | **fixed** | `BANGLATAU_ALLOW_HOST_EXECUTION` gate |
| 6 | No canary / hidden split | **fixed (tooling)** | canary module, hidden-split commitment |
| 7 | `$5` budget guard | **fixed** | `$50` default |
| 8 | Unpinned user simulator | **fixed** | pinned + provenance fields |
| 9 | Unverified arXiv IDs | **fixed** | references reduced to verified entries |
| 10 | Fiverr/social links in research README | **fixed** | research contact is GitHub issues |

## Launch gates

A credible launch requires all of the following:

1. **Model matrix:** 8–12 models × `C0`–`C3` × `k=4` on the 192-task core,
   with `dry_run: false` and verifiable attestations.
2. **Human evidence:** 2–3 annotators complete all 192 tasks; report
   naturalness, register fidelity, task validity, and agreement.
3. **Judge calibration:** ~200 labels; report accuracy, κ, and α.
4. **Frozen `v1.1`:** all fixes ship as a new manifest; `v1.0` remains
   byte-identical.
5. **Paper:** a real draft with measured results and an explicit limitations
   section.
6. **Docs:** README, README.bn, conditions, dashboard, paper, and leaderboard
   agree on counts and scope.
7. **Release artifacts:** HF dataset card, PyPI, Zenodo, GitHub release, Pages.

A **preview** may ship with gates 1 and 2 reduced to 3–5 models and a smaller
human sample, but every missing cell must be labelled `unmeasured`.

The `v1.1` freeze procedure is in [`versioning.md`](versioning.md). `v1.0`
stays byte-identical; task-content fixes ship only in a new manifest.

## Current evidence

The only populated model row is a genuine local smoke baseline:

- manifest `v10.0-lite`, domain `mfs`, condition `C1`, 3 tasks;
- agent and simulator `ollama/qwen3.5:9b`, digest `d63f830f28d5`;
- pass^1 `0.0` (0/3), 110,085 tokens, 290.3 s, `$0`;
- attestation verifies.

This is a pipeline smoke test. It is **not** evidence of Bangla agent
capability, and it must not be shown as a model ranking.

## Environment policy

- Default: disposable Docker with `--network none` for `C11`/`C15`/`C18`.
- Inside the project container: `BANGLATAU_SANDBOX_MODE=container`; the
  container itself must be started with `--network none`.
- Local development only: `BANGLATAU_ALLOW_HOST_EXECUTION=1`. Never set this
  for a published run.
- A result produced with host opt-in is not launch-eligible.

## Version policy

- `v1.0` is frozen; never edit its tasks or hashes.
- Fixes ship as `v1.1` with a changelog and a new manifest.
- The 28 historical manifests remain immutable.
- The launch leaderboard only accepts `v1.1` (or `v1.0` for historical
  comparison) runs with `dry_run: false`.
