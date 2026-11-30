"""Phase 6d unit tests: multi-turn GRPO environment reset/step/done."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import grpo  # noqa: E402
import grpo_env  # noqa: E402
from banglatau.domains import load_domain  # noqa: E402
from banglatau.simulator import MockUserSimulator  # noqa: E402


def _env():
    domain = load_domain("mfs", root=grpo_env.DOMAINS)
    task = domain.tasks[0]
    return grpo_env.BanglaTauGymEnv(
        "mfs", task, "C2", simulator=MockUserSimulator(), root=grpo_env.DOMAINS
    )


def test_reset_creates_fresh_state_and_user_turn() -> None:
    env = _env()
    observation = env.reset()
    assert observation["turns"] == 1
    assert observation["last"]["role"] == "user"
    assert env.db == load_domain("mfs", root=grpo_env.DOMAINS).db
    assert env.calls == [] and not env.done


def test_step_executes_tool_and_done_scores() -> None:
    env = _env()
    env.reset()
    _observation, _, done, info = env.step(
        {"name": "get_balance", "args": {"phone": "01000000901"}}
    )
    assert not done and env.calls == ["get_balance"]
    assert '"balance"' in info["observation"]
    final, reward, done, _ = env.step(None, agent_text=" ".join(env.task.required_outputs))
    assert done and final["done"]
    assert reward["correct_tool_sequence_prefix"] == 1.0
    assert reward["total"] > 0


def test_unknown_tool_is_reported_without_crashing() -> None:
    env = _env()
    env.reset()
    _, _, done, info = env.step({"name": "no_such_tool", "args": {}})
    assert not done and "unknown tool" in info["observation"]
    assert env.calls == ["no_such_tool"]


def test_golden_rollout_from_mock_policy_reaches_task_success() -> None:
    domain = load_domain("mfs", root=grpo_env.DOMAINS)
    task = domain.tasks[0]
    env = grpo_env.BanglaTauGymEnv("mfs", task, "C2", root=grpo_env.DOMAINS)
    reward = grpo.rollout(env, grpo.GoldenPolicy(task), 30)
    assert reward["task_success"] == 1.0
    assert reward["total"] == 1.2
