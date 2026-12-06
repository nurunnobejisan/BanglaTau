# Hugging Face export

Verified task counts across splits:
- Frozen `v1.0` eval (`domains/`): **192** tasks (`bank`: 43, `fcommerce`: 54, `mfs`: 60, `telecom`: 35)
- Frozen `v2.0` stress eval (`eval/v2.0/domains/`): **24** tasks (`bank`: 6, `fcommerce`: 6, `mfs`: 6, `telecom`: 6)
- Frozen `v3.0` dual-control & cross-domain eval (`eval/v3.0/domains/`): **124** tasks (`mfs` dual: 12, `telecom` dual: 12, `logistics`: 40, `utility`: 40, `cross_domain`: 20)
- Frozen `v3.0-safe` security track (`eval/v3.0-safe/domains/`): **44** tasks (`bank`: 3, `fcommerce`: 8, `mfs`: 14, `telecom`: 10, `utility`: 9)
- Frozen `v4.0-vision` multimodal track (`eval/v4.0-vision/domains/`): **30** tasks
- Frozen `v4.0-voice` spoken Bangla track (`eval/v4.0-voice/domains/`): **24** tasks
- Frozen `v4.0-chrono` multi-session track (`eval/v4.0-chrono/domains/`): **24** tasks
- Frozen `v4.0-org` RBAC handoff track (`eval/v4.0-org/domains/`): **24** tasks
- Sample `v4.0-live/2026-Q4` metamorphic split: **12** tasks
- Decontaminated `train/` (`train/tasks/`): **2,560** tasks

Run `uv run banglatau export-hf --out hf/data` (or `--taskset v4.0-vision` / `all`) to generate `tasks.jsonl` and a dataset card.
