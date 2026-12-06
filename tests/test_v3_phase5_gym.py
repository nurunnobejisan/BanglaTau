"""Tests for v3.0 Phase 5: BanglaTau-Gym verifiable RL environment."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from banglatau.agent import AgentReply, MockAgent
from banglatau.gym_env import BanglaTauEnv

ROOT = Path(__file__).resolve().parent.parent


def test_gym_blocks_eval_splits_by_default() -> None:
    for bad_root in (
        ROOT / "domains",
        ROOT / "eval" / "v2.0" / "domains",
        ROOT / "eval" / "v3.0" / "domains",
    ):
        with pytest.raises(PermissionError, match="allow_eval=False"):
            BanglaTauEnv("mfs", root=bad_root)

    # Explicitly opting in succeeds
    env = BanglaTauEnv("mfs", root=ROOT / "domains", allow_eval=True)
    obs, info = env.reset(condition="C2")
    assert obs["domain"] == "mfs"
    assert info["state_hash"].startswith("sha256:")


def test_gym_rollout_binary_and_shaped_rewards() -> None:
    # Default points cleanly to train/domains
    env_bin = BanglaTauEnv("mfs", reward_mode="binary", max_steps=10)
    obs, _ = env_bin.reset(condition="C2")
    task = env_bin.task
    assert task is not None

    mock = MockAgent(mode="perfect", language="banglish")
    mock.reset(task)

    terminated = False
    truncated = False
    last_reward = 0.0
    last_info: dict[str, object] = {}
    while not (terminated or truncated):
        reply = mock.act(obs["messages"])
        obs, last_reward, terminated, truncated, last_info = env_bin.step(reply)

    assert terminated is True
    assert truncated is False
    assert last_reward == 1.0
    assert last_info["reward_breakdown"]["task_success"] == 1.0  # type: ignore[index]

    # Same task in shaped mode with <tool_call> string turns
    env_shaped = BanglaTauEnv("mfs", reward_mode="shaped", max_steps=10)
    obs2, _ = env_shaped.reset(task_id=task.id, condition="C2")
    for act in task.expected_actions:
        turn_str = (
            f"<tool_call>{json.dumps({'name': act.tool, 'arguments': dict(act.args)})}</tool_call>"
        )
        obs2, r_mid, term, trunc, _ = env_shaped.step(turn_str)
        assert not term and not trunc
        assert r_mid == 0.0

    mock2 = MockAgent(mode="perfect", language="banglish")
    mock2.reset(task)
    _ = mock2.act([])  # skip tool turn
    done_reply = mock2.act(obs2["messages"])
    terminated = False
    while not terminated:
        _, final_r, terminated, _, fin_info = env_shaped.step(done_reply.content)
    bd = fin_info["reward_breakdown"]
    assert bd["task_success"] == 1.0
    assert bd["db_match"] == 0.7
    assert bd["outputs_ok"] == 0.3
    assert final_r >= 1.0


def test_gym_penalizes_tui_and_truncates_on_max_steps() -> None:
    env = BanglaTauEnv("mfs", reward_mode="shaped", max_steps=1)
    from banglatau.hashing import db_hash

    init_hash = db_hash(env.domain.fresh_db())
    mut_task = next(t for t in env.domain.tasks if t.final_db_hash != init_hash)
    env.reset(task_id=mut_task.id, condition="C1")
    _, r1, term1, trunc1, info1 = env.step("তুই অপেক্ষা কর।")
    assert term1 is False
    assert trunc1 is True
    assert info1["reward_breakdown"]["address_penalty"] == -0.2
    assert info1["reward_breakdown"]["task_success"] == 0.0
    assert r1 < 0.2
    # Stepping after end raises
    with pytest.raises(RuntimeError):
        env.step(AgentReply(content="extra"))
