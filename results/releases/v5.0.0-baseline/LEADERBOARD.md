# BanglaTau v5.0.0 — first real-model baseline

Generated from saved raw trajectories by `scripts/build_baseline_release.py`. No hand-entered scores. Mock/dry runs are excluded.

- Benchmark: `v5.0.0` · taskset `v1.0` · scorer `2.1.0` · conditions `C0, C1, C2, C3` · trials/task `4`
- Reference user: `{'model': 'ollama/qwen3.5:9b', 'prompt_template': 'banglatau.simulator.build_simulator_prompt', 'prompt_template_sha256': 'sha256:286100b12a53e7463dc86feab9c006d5aa85715b5325cac542ea1057e081fde9', 'temperature': 0.7, 'max_turns': 30, 'seed_policy': 'fixed seed 0; per-trial namespace sha256(task.id)[:8] via set_trial'}`
- Pin drift: none
- CMI language fidelity: **Provisional (Pending CMI Freeze)** (manifest missing)

## Measured models

| Tier | Model ID(s) | pass@1 | pass^1 | pass^2 | pass^3 | pass^4 | task_failure | fidelity_failure | infra_error | tokens_in | tokens_out | cost_usd | runtime_s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| tier1_open_weight | `ollama/qwen3.5:9b` | 0.0000 | 0.0000 | Unmeasured / Pending | Unmeasured / Pending | Unmeasured / Pending | 1 | 0 | 0 | 22103 | 269 | $0.000000 | 139.35 |

## Coverage matrix

| Tier | Domain | C0 | C1 | C2 | C3 |
|---|---|---|---|---|---|
| tier1_open_weight | mfs | Unmeasured / Pending | Unmeasured / Pending | Unmeasured / Pending | Unmeasured / Pending |

## Unmeasured / Deferred Scope

- Any cell above marked `Unmeasured / Pending` has **no** saved raw artifact; no score is inferred from another model, tier, domain or condition.
- Web leaderboard UI redesign, new task categories/conditions and `BanglaTau-Train` fine-tuning are **deferred** under this release's scope lock.
- CMI-dependent language-fidelity metrics are provisional until `tests/data/cmi_gold.manifest.json` is verified against the current gold file.
