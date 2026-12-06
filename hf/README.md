# Hugging Face export

Verified task counts across splits:
- Frozen `v1.0` eval (`domains/`): **192** tasks (`bank`: 43, `fcommerce`: 54, `mfs`: 60, `telecom`: 35)
- Frozen `v2.0` stress eval (`eval/v2.0/domains/`): **24** tasks (`bank`: 6, `fcommerce`: 6, `mfs`: 6, `telecom`: 6)
- Decontaminated `train/` (`train/tasks/`): **2,560** tasks

Run `uv run banglatau export-hf --out hf/data` (or `--taskset v2.0` / `--taskset all`) to generate `tasks.jsonl` and a dataset card.
