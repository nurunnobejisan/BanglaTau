# BanglaTau-Gym: Verifiable RL & Post-Training Guide

`BanglaTauEnv` provides a zero-GPU, deterministic Gymnasium-style multi-turn
environment (`reset` / `step`) backed by exact database state hashes, policy
checks, and Bangla language-fidelity scoring.

## Quickstart

```python
from banglatau.gym_env import BanglaTauEnv

# Defaults to train/domains and refuses domains/ or eval/ splits unless allow_eval=True
env = BanglaTauEnv("mfs", reward_mode="shaped")
obs, info = env.reset(task_id=env.domain.tasks[0].id, condition="C2")

# Step with native AgentReply or raw ReAct / <tool_call> strings
obs, reward, terminated, truncated, info = env.step(
    '<tool_call>{"name": "get_balance", "args": {"phone": "01000000101"}}</tool_call>'
)
```

## Anti-Leakage Split Guardrail

- `BanglaTauEnv(domain_name)` defaults to `root=repo_root() / "train" / "domains"`
  with `allow_eval=False`.
- Attempting to pass `domains/` or `eval/` without `allow_eval=True` raises
  `PermissionError` to prevent accidental RL rollouts on frozen evaluation tasks.

## Offline Post-Training Recipes (`scripts/train/`)

All recipes run cleanly without paid cloud APIs:
1. **SFT Export (`scripts/train/export_sft.py`)** — builds `<think>...</think>` +
   `<tool_call>` JSONL datasets from `train/tasks/`.
2. **Rejection Sampling (`scripts/train/rejection_sample.py`)** — filters verified
   multi-turn trajectories using `BanglaTauEnv` / `grpo_env.py` reward.
3. **GRPO Rollouts (`scripts/train/grpo_env.py`, `scripts/train/train_grpo.py`)** —
   CPU/GPU verifiable policy optimization using binary + shaped reward decomposition.
4. **DPO Preference Pairs (`scripts/train/dpo.py`)** — constructs chosen/rejected
   pairs from high-reward vs policy-violating / `tui`-violating rollouts.
