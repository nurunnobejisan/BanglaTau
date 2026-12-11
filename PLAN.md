# BanglaTau launch plan

**Status:** remediation in progress. `v21.0.0` is a research-suite release, not a
launch-ready benchmark. The launch scope is deliberately smaller than the
research suite.

## Launch scope

| Item | Launch scope | Status |
|---|---|---|
| Conditions | `C0`–`C3` only | fixed |
| Domains | `mfs`, `fcommerce`, `bank`, `telecom` | fixed |
| Tasks | frozen `v1.0` core, **192** | immutable |
| Trials | `k=4` | required |
| Models | 8–12 for a credible launch; 3–5 for a labelled preview | not yet run |
| Human validation | 2–3 native speakers, all 192 tasks + 200 judge-calibration labels | not yet collected |
| Execution | Docker `--network none`, or explicit host opt-in for development | enforced |
| Budget | `$50` default guard, explicit per-run override | enforced |
| Simulator | pinned `openai/gpt-4.1-mini` reference for real runs | enforced |

Everything outside `C0`–`C3` and the four-domain core is **experimental**. It
must be labelled as such in the README, dashboard, paper, and leaderboard. No
`C4`–`C24` score may be presented as a launch claim.

## Why this scope

- The 192-task `v1.0` core is the only suite with a frozen, byte-identical
  manifest and a long-standing 192/192 oracle replay.
- It covers four genuinely different tool/policy environments and all three
  Bangla registers (`তুই`, `তুমি`, `আপনি`).
- `C0`–`C3` isolate the language/script/policy variables the paper is actually
  about. The other 21 conditions are valuable research directions, but they
  multiply the evaluation matrix faster than they add validated evidence.
- A 192 × 4 × 4 matrix is 3,072 episodes per model: large enough to be
  credible, small enough to finish.

## Workstreams

### 1. Evidence

1. Run a stratified 10% pilot with three models (cheap, mid, strong) on
   `C0`–`C3`. Read at least 50 transcripts.
2. Fix simulator, scoring, and task-validity failures found in the pilot.
3. Freeze fixes as a **new `v1.1` manifest**. Never mutate `v1.0` hashes.
4. Run the full 8–12 model × `C0`–`C3` × `k=4` matrix with attestations.

### 2. Human validation

1. Recruit 2–3 native Bangla speakers with customer-service or annotation
   experience.
2. Rate all 192 core tasks for task validity, naturalness, register fidelity,
   and first critical error.
3. Collect ~200 judge-calibration labels from the same pool.
4. Report inter-annotator agreement (Cohen's κ / Krippendorff's α) and
   adjudicate disagreements.

### 3. Security and reproducibility

- Host shell/code/meta execution is fail-closed by default.
- `C11`, `C15`, and `C18` require the offline container or an explicit
  development opt-in.
- Every result records agent model, simulator model, simulator source, manifest
  hash, condition fingerprint, token usage, and cost.
- Canary scanning and a committed hidden-split commitment are part of the
  release gate.

### 4. Documentation and release

- Reconcile README, README.bn, conditions, dashboard, paper, and CITATION.
- Remove stale v0.1.0 claims; mark historical docs as historical.
- Publish only measured numbers. `unmeasured` is a valid status.
- Tag the release only after the evidence, human labels, and paper draft exist.

## Timeline

| Week | Milestone |
|---|---|
| 1 | Phase 0 docs/security fixes; pilot harness; human kit |
| 2 | 3-model pilot; transcript review; scoring fixes |
| 3 | Human validation round 1; judge calibration |
| 4 | Freeze `v1.1`; preview release if only 3–5 models are ready |
| 5–6 | Full model matrix; human adjudication; paper results |
| 7 | Paper, dataset card, attestations, leaderboard |
| 8 | Credible launch; Pages and release artifacts |

A **preview** can ship in 3–4 weeks with 3–5 models, explicit `unmeasured`
cells, and the experimental label. A **credible launch** needs the full 6–8
weeks.

## Success criteria

- [ ] `v1.0` hashes unchanged; `v1.1` is a new manifest with documented deltas.
- [ ] 8–12 models × `C0`–`C3` × `k=4`, all with `dry_run: false` and valid
      attestations.
- [ ] 2–3 annotators complete all 192 tasks; agreement is reported.
- [ ] ~200 judge-calibration labels; judge agreement is reported.
- [ ] Canary scan clean; hidden-split commitment published.
- [ ] No host execution without container/opt-in.
- [ ] README, paper, dashboard, and leaderboard agree on every count.
- [ ] No fabricated or mock-only score appears in launch material.

## Non-goals for launch

- Validating all 25 conditions.
- Claiming state-of-the-art performance.
- Shipping paid hosted evaluation as a requirement.
- Treating the 3-task Ollama smoke as model coverage.
