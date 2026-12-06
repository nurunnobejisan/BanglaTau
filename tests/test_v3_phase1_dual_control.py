"""Tests for v3.0 Phase 1: Dual-Control Simulation Engine."""

from __future__ import annotations

from pathlib import Path

from banglatau.agent import MockAgent
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.hashing import db_hash, joint_state_hash, verify_joint_hash
from banglatau.oracle import execute_actions, replay, run_oracle_all
from banglatau.runner import run_episode
from banglatau.schema import Task
from banglatau.scoring import score_episode
from banglatau.simulator import MockUserSimulator

V3_DOMAINS = Path(__file__).resolve().parent.parent / "eval" / "v3.0" / "domains"


def test_joint_state_hash_backward_compatible() -> None:
    db = {"accounts": [{"phone": "01000000101", "balance": 100}]}
    assert joint_state_hash(db) == db_hash(db)
    assert joint_state_hash(db, None) == db_hash(db)
    assert verify_joint_hash(db, db_hash(db), None)

    u_state = {"app_version": "2.6.0", "app_up_to_date": True}
    joint = joint_state_hash(db, u_state)
    assert joint.startswith("sha256:")
    assert joint != db_hash(db)
    assert verify_joint_hash(db, joint, u_state)
    assert not verify_joint_hash(db, joint, {"app_version": "2.3.1"})


def test_execute_actions_signature_preserved_for_v1() -> None:
    mfs = load_domain("mfs")
    task = mfs.tasks[0]
    res = replay(task, mfs)
    assert res.ok is True
    db, outputs, err = execute_actions(task, mfs)
    assert err is None
    assert isinstance(outputs, list)
    assert db_hash(db) == task.final_db_hash


def test_v3_dual_control_oracle_passes_all_24_tasks() -> None:
    report = run_oracle_all(root=V3_DOMAINS)
    assert set(report.keys()) == {"mfs", "telecom"}
    assert len(report["telecom"]) == 12
    assert len(report["mfs"]) == 12
    for domain_results in report.values():
        for res in domain_results:
            assert res.ok, f"{res.task_id} failed: {res.error}"


def test_dual_control_episode_mock_agent_and_simulator() -> None:
    telecom = load_domain("telecom", root=V3_DOMAINS)
    task = next(t for t in telecom.tasks if t.id == "telecom-3001")
    ep = run_episode(
        task,
        telecom,
        MockAgent(mode="perfect", language="bangla"),
        MockUserSimulator(),
        get_condition("C1"),
    )
    assert ep.final_user_state is not None
    assert ep.final_user_state["airplane_mode"] is False
    assert ep.final_user_state["last_ussd"] == "*121#"
    assert [c.name for c in ep.user_tool_calls] == ["toggle_airplane_mode", "dial_ussd"]
    score = score_episode(task, ep)
    assert score.db_match is True
    assert score.reward == 1
    assert score.detail["dual_control"] is True
    assert score.detail["user_tool_calls"] == ["toggle_airplane_mode", "dial_ussd"]


def test_dual_control_user_tool_limit_enforced() -> None:
    class _SpamSimulator:
        def reset(self, task: Task, profile: object) -> None:
            self._calls = 0

        def respond(self, history: list[dict[str, str]]) -> str:
            self._calls += 1
            if self._calls == 1:
                return "help my phone has no signal"
            if self._calls == 2:
                return "\n".join(
                    ['[USER_TOOL: toggle_airplane_mode {"enabled": false}]'] * 5
                )
            return "###DONE###"

    telecom = load_domain("telecom", root=V3_DOMAINS)
    task = next(t for t in telecom.tasks if t.id == "telecom-3001")
    ep = run_episode(
        task,
        telecom,
        MockAgent(mode="perfect", language="english"),
        _SpamSimulator(),
        get_condition("C0"),
        max_user_tools=2,
    )
    errors = [c.error for c in ep.user_tool_calls if c.error]
    assert len(ep.user_tool_calls) == 5
    assert len(errors) == 3
    assert "limit (2) exceeded" in (errors[0] or "")


def test_dual_control_missing_user_action_fails_joint_hash() -> None:
    class _PassiveSimulator:
        def reset(self, task: Task, profile: object) -> None:
            self._turn = 0

        def respond(self, history: list[dict[str, str]]) -> str:
            self._turn += 1
            return "help please" if self._turn == 1 else "###DONE###"

    mfs = load_domain("mfs", root=V3_DOMAINS)
    task = next(t for t in mfs.tasks if t.id == "mfs-3001")
    ep = run_episode(
        task,
        mfs,
        MockAgent(mode="perfect", language="bangla"),
        _PassiveSimulator(),
        get_condition("C1"),
    )
    score = score_episode(task, ep)
    assert score.db_match is False
    assert score.reward == 0
    assert "wrong_tool" in score.failure_labels or "wrong_args" in score.failure_labels
