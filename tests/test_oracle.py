from __future__ import annotations

from banglatau.domains import load_domain
from banglatau.oracle import (
    OracleFailure,
    _call_tool,
    execute_actions,
    replay,
    run_oracle,
    run_oracle_all,
    summarize,
)
from banglatau.schema import ExpectedAction, load_tasks
from banglatau.tasksets import load_manifest


def test_oracle_all_ok():
    report = run_oracle_all()
    summary = summarize(report)
    assert summary["ok"] is True
    assert summary["failed_tasks"] == 0
    assert summary["total_tasks"] == load_manifest("v1.0")["total_tasks"]


def test_oracle_single_domain():
    results = run_oracle("mfs")
    assert len(results) == load_manifest("v1.0")["per_domain_counts"]["mfs"]
    assert all(r.ok for r in results)


def test_replay_one_task():
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    res = replay(task, domain)
    assert res.ok is True
    assert res.replayed_hash == task.final_db_hash


def test_execute_actions_returns_outputs():
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    _db, outputs, err = execute_actions(task, domain)
    assert err is None
    assert len(outputs) == len(task.expected_actions)


def test_oracle_bad_task_hash_mismatch():
    # Manually tamper a task's hash would fail; instead test replay detection via wrong domain DB
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    # change expected hash
    tampered = task.model_copy(update={"final_db_hash": "sha256:" + "f" * 64})
    res = replay(tampered, domain)
    assert res.ok is False
    assert "hash" in (res.error or "").lower() or res.replayed_hash != tampered.final_db_hash


def test_oracle_call_tool_unknown():
    domain = load_domain("mfs")
    import pytest

    with pytest.raises(OracleFailure):
        _call_tool(domain.tools, "nope_tool", {}, domain.fresh_db())


def test_oracle_call_tool_bad_args():
    domain = load_domain("mfs")
    import pytest

    with pytest.raises(OracleFailure):
        _call_tool(domain.tools, "get_balance", {"phone": 123}, domain.fresh_db())


def test_oracle_call_tool_tool_error():
    domain = load_domain("mfs")
    import pytest

    with pytest.raises(OracleFailure):
        _call_tool(domain.tools, "get_transaction", {"txn_id": "NOPE"}, domain.fresh_db())


def test_oracle_execute_actions_error():
    domain = load_domain("mfs")
    from banglatau.schema import load_tasks

    task = load_tasks("mfs")[0]
    bad_task = task.model_copy(update={"expected_actions": [ExpectedAction(tool="nope", args={})]})
    _db, _outputs, err = execute_actions(bad_task, domain)
    assert err is not None
    assert "unknown tool" in err


def test_oracle_replay_error():
    domain = load_domain("mfs")
    from banglatau.schema import load_tasks

    task = load_tasks("mfs")[0]
    bad_task = task.model_copy(update={"expected_actions": [ExpectedAction(tool="nope", args={})]})
    res = replay(bad_task, domain)
    assert res.ok is False
    assert res.error is not None
    d = res.as_dict()
    assert d["ok"] is False


def test_oracle_unknown_tool_error_includes_action_context_and_sorted_tools():
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    bad_task = task.model_copy(update={"expected_actions": [ExpectedAction(tool="nope", args={})]})
    result = replay(bad_task, domain)
    assert result.error is not None
    for expected in (f"task_id={task.id}", "step=0", "side=agent", "tool=nope", "available_tools="):
        assert expected in result.error
    available = result.error.split("available_tools=", 1)[1].split(":", 1)[0].split(",")
    assert available == sorted(available)
    assert result.as_dict()["error_context"] == {
        "task_id": task.id, "step": 0, "side": "agent", "tool": "nope", "available_tools": available
    }


def test_oracle_hash_mismatch_includes_both_hashes_and_context():
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    tampered = task.model_copy(update={"final_db_hash": "sha256:" + "f" * 64})
    result = replay(tampered, domain)
    assert result.error is not None
    assert f"replayed_hash={result.replayed_hash}" in result.error
    assert f"expected_hash={tampered.final_db_hash}" in result.error
    assert f"task_id={task.id}" in result.error
    assert "side=oracle" in result.error and "tool=hash" in result.error and "step=" in result.error


def test_oracle_error_dict_preserves_existing_keys_and_adds_context():
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    bad_task = task.model_copy(update={"expected_actions": [ExpectedAction(tool="nope", args={})]})
    data = replay(bad_task, domain).as_dict()
    assert {"task_id", "ok", "replayed_hash", "expected_hash", "error"}.issubset(data)
    assert data["error_context"]["task_id"] == task.id
