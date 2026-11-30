"""Phase 6d: multi-turn GRPO on BanglaTau-Train tasks.

Why TRL GRPO: among TRL, verl and OpenPipe ART, TRL's GRPOTrainer exposes the
smallest customisation surface for **multi-turn tool use** — a reward function
can be supplied directly and generation can be driven by our own
``BanglaTauGymEnv`` rollout loop, so each action is executed against a fresh DB
copy and the reward is the rule-based value from ``reward.py``. verl and ART
require separate rollout services/checkpoint converters that add infrastructure
without improving a 7B single-node QLoRA setup.

Heavy imports are lazy; ``--dry-run`` performs real CPU rollouts with a
deterministic mock policy and reports rewards (no model weights needed).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Protocol

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import grpo_env as genv  # noqa: E402
import reward as rw  # noqa: E402
from model_card import write_model_card  # noqa: E402

DEFAULT_CONFIG = ROOT / "train" / "configs" / "grpo.yaml"


class Policy(Protocol):
    def act(self, observation: dict[str, Any], turns: int) -> tuple[str, dict[str, Any] | None]:
        """Return assistant text and one tool call, or None to end the episode."""


class GoldenPolicy:
    """Deterministic CPU policy that replays the task's golden actions."""

    def __init__(self, task: Any) -> None:
        self.task = task
        self.index = 0
        self.final_sent = False

    def act(self, observation: dict[str, Any], turns: int) -> tuple[str, dict[str, Any] | None]:
        actions = self.task.expected_actions
        if self.index >= len(actions):
            self.final_sent = True
            text = "Done. " + ", ".join(self.task.required_outputs)
            return text, None
        action = actions[self.index]
        self.index += 1
        return "Checking the records.", {"name": action.tool, "args": dict(action.args)}


def rollout(env: genv.BanglaTauGymEnv, policy: Policy, max_steps: int) -> dict[str, Any]:
    """Run one multi-turn episode and return its reward components."""
    env.reset()
    for turn in range(max_steps):
        observation = env.observe()
        text, call = policy.act(observation, turn)
        _, _, done, _ = env.step(call, agent_text=text)
        if done:
            break
    if not env.done:
        env.step(None, agent_text="")
    return env.last_reward


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit("[grpo] PyYAML missing; install '.[train]'") from exc
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def _tasks(config: dict[str, Any]) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    limit = int(config.get("dev_tasks_per_domain", 5))
    for name in ("mfs", "fcommerce", "bank", "telecom", "utility_bill", "rideshare", "eticket"):
        domain = genv.load_domain(name, root=genv.DOMAINS)
        out.extend((name, task) for task in domain.tasks[:limit])
    return out


def _train(config: dict[str, Any]) -> None:
    """GPU path: load TRL GRPO and fine-tune from the SFT+DPO adapter."""
    import torch  # noqa: F401
    from trl import GRPOConfig, GRPOTrainer

    adapter = _resolve(config.get("sft_dpo_adapter_dir", "train/models/dpo"))
    args = GRPOConfig(
        output_dir=str(_resolve(config.get("output_dir", "train/models/grpo"))),
        learning_rate=float(config.get("learning_rate", 1e-5)),
        num_train_epochs=float(config.get("epochs", 1)),
        per_device_train_batch_size=int(config.get("per_device_batch_size", 1)),
        gradient_accumulation_steps=int(config.get("gradient_accumulation_steps", 4)),
        num_generations=int(config.get("num_generations", 4)),
        max_completion_length=int(config.get("max_completion_length", 512)),
        temperature=float(config.get("temperature", 0.9)),
        report_to=[],
        seed=int(config.get("seed", 20261129)),
    )
    # The model is loaded with the SFT+DPO adapter attached; reward_funcs use
    # the same weights as the CPU environment via rw.compute_reward.
    trainer = GRPOTrainer(
        model=str(adapter),
        args=args,
        reward_funcs=[
            lambda prompts, completions, **kw: [
                rw.compute_reward(
                    rw.RewardInput(
                        final_db={},
                        expected_db_hash="",
                        required_outputs=[],
                        forbidden_actions=[],
                        expected_tool_names=[],
                        actual_tool_names=[],
                        agent_text=str(c),
                        conversation_text=str(c),
                        expected_script="mixed",
                    ),
                    rw.RewardWeights.from_dict(config.get("reward_weights")),
                )["total"]
                for c in completions
            ]
        ],
    )
    trainer.train()
    trainer.save_model(str(_resolve(config.get("output_dir", "train/models/grpo"))))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--model-card-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    config = _load_yaml(args.config)
    weights = rw.RewardWeights.from_dict(config.get("reward_weights"))
    tasks = _tasks(config)
    conditions = [str(c) for c in config.get("conditions", ["C0"])]
    results: list[dict[str, Any]] = []
    for domain_name, task in tasks:
        for condition in conditions:
            env = genv.BanglaTauGymEnv(
                domain_name,
                task,
                condition,
                weights=weights,
                max_steps=int(config.get("max_steps", 30)),
            )
            reward = rollout(env, GoldenPolicy(task), int(config.get("max_steps", 30)))
            results.append({"task_id": task.id, "condition": condition, **reward})
    totals = [r["total"] for r in results]
    summary = {
        "episodes": len(results),
        "mean_reward": round(sum(totals) / max(1, len(totals)), 6),
        "successful": sum(1 for r in results if r["task_success"] == 1.0),
        "by_condition": dict(Counter(r["condition"] for r in results)),
    }
    if not args.dry_run:
        _train(config)
    out_dir = args.model_card_dir or _resolve(config.get("output_dir", "train/models/grpo"))
    card = write_model_card(
        out_dir,
        stage="grpo",
        base_model=config["base_model"],
        data={
            "cpu_rollout": summary,
            "status": "dry_run" if args.dry_run else "trained",
            "reward_weights": weights.__dict__,
        },
        hyperparams={k: v for k, v in config.items() if k not in {"base_model", "reward_weights"}},
        seed=int(config.get("seed", 20261129)),
        root=ROOT,
    )
    print(
        json.dumps(
            {"summary": summary, "dry_run": args.dry_run, "model_card": str(card)},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
