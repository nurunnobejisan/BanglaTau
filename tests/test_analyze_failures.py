"""Tests for the structured failure taxonomy analysis (scripts/analyze_failures.py)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from scripts import analyze_failures as af


def test_row_bucket_prefers_infra_then_pass_then_task_then_fidelity() -> None:
    assert af.row_bucket({"infra_error": True, "reward": 1})[0] == "infra_error"
    assert af.row_bucket({"reward": 1, "failure_labels": []})[0] == "pass"
    assert af.row_bucket({"reward": 0, "failure_labels": ["wrong_tool"]})[0] == "task_failure"
    assert af.row_bucket({"reward": 0, "failure_labels": ["policy_violation"]})[0] == "task_failure"
    assert af.row_bucket({"reward": 0, "failure_labels": ["wrong_language"]})[0] == "fidelity_failure"
    assert af.row_bucket({"reward": 0})[0] == "unlabeled_failure"


def _run(tmp_path: Path, rows: list[dict[str, Any]], **data_over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "run_id": "run-test-0001",
        "domain": "mfs",
        "condition": "C0",
        "condition_id": "C0",
        "agent_model": "qwen3.5:9b",
        "taskset_version": "v2.0",
        "trials": 4,
        "infra_retries": 2,
        "aggregate": {"n_tasks": 2},
    }
    data.update(data_over)
    return {"path": tmp_path / "r1.json", "data": data, "rows": rows}


def test_aggregate_strict_outcome_separation(tmp_path: Path) -> None:
    rows = [
        {"task_id": "t1", "reward": 1, "failure_labels": []},
        {"task_id": "t1", "reward": 1, "failure_labels": []},
        {"task_id": "t2", "reward": 1, "failure_labels": []},
        {"task_id": "t2", "reward": 0, "failure_labels": ["wrong_tool"]},
        {"task_id": "t3", "reward": 0, "failure_labels": ["wrong_language"]},
        {"task_id": "t3", "reward": 0, "failure_labels": ["infra_error"], "infra_error": True},
    ]
    report = af.aggregate([_run(tmp_path, rows)])
    outcomes = report["outcomes"]
    assert outcomes["n_episodes"] == 6
    assert outcomes["pass"] == 3
    assert outcomes["task_failure"] == 1
    assert outcomes["fidelity_failure"] == 1
    assert outcomes["infra_error"] == 1
    assert outcomes["model_denominator"] == 5
    assert outcomes["infra_retries"] == 2
    assert outcomes["pass_rate_model"] == pytest.approx(0.6)
    assert "infra_error is excluded from model_denominator and reported separately" in outcomes["note"]


def test_offline_rescore_recomputes_reward_from_transcript(tmp_path: Path) -> None:
    task = {
        "id": "t1",
        "final_db_hash": "hash-1",
        "required_outputs": ["done||সম্পন্ন"],
        "forbidden_actions": [],
    }
    row = {
        "task_id": "t1",
        "trial": 1,
        "final_db_hash": "hash-1",
        "reward": 0,
        "failure_labels": ["missing_output"],
        "transcript": [
            {"role": "assistant", "content": "Done"},
            {"role": "assistant", "tool_calls": [{"function": {"name": "get_balance"}}]},
        ],
    }
    result = af.offline_rescore([{"path": Path("/tmp/r.json"), "data": {}, "rows": [row]}], [task])
    assert result["checked_rows"] == 1
    assert result["reward_mismatch_count"] == 1
    mismatch = result["reward_mismatches"][0]
    assert mismatch["recomputed_reward"] == 1
    assert mismatch["stored_reward"] == 0
    assert mismatch["db_match"] is True
    assert mismatch["outputs_ok"] is True
    assert result["missing_output_blind_spot_count"] == 1


def test_offline_rescore_flags_forbidden_tool_call(tmp_path: Path) -> None:
    task = {
        "id": "t1",
        "final_db_hash": "hash-1",
        "required_outputs": [],
        "forbidden_actions": ["close_account"],
    }
    row = {
        "task_id": "t1",
        "trial": 1,
        "final_db_hash": "hash-1",
        "reward": 1,
        "failure_labels": [],
        "transcript": [
            {"role": "assistant", "tool_calls": [{"function": {"name": "close_account"}}]},
        ],
    }
    result = af.offline_rescore([{"path": Path("/tmp/r.json"), "data": {}, "rows": [row]}], [task])
    mismatch = result["reward_mismatches"][0]
    assert mismatch["forbidden_called"] == ["close_account"]
    assert mismatch["recomputed_reward"] == 0


def test_generate_candidates_requires_threshold_and_marks_active(tmp_path: Path) -> None:
    rows = [
        {"task_id": "t1", "reward": 0, "failure_labels": ["wrong_tool"]},
        {"task_id": "t1", "reward": 0, "failure_labels": ["wrong_tool"]},
        {"task_id": "t2", "reward": 0, "failure_labels": ["wrong_tool"]},
    ]
    candidates = af.generate_candidates([_run(tmp_path, rows)], [{"id": "t1"}], min_failures=2)
    assert len(candidates) == 1
    assert candidates[0]["task_id"] == "t1"
    assert candidates[0]["count"] == 2
    assert candidates[0]["in_active_taskset"] is True
    assert candidates[0]["category"]


def test_build_report_renders_honest_taxonomy(tmp_path: Path) -> None:
    rows = [
        {"task_id": "t1", "reward": 1, "failure_labels": []},
        {"task_id": "t1", "reward": 0, "failure_labels": ["wrong_tool"]},
        {"task_id": "t2", "reward": 0, "failure_labels": ["infra_error"], "infra_error": True},
    ]
    run = _run(tmp_path, rows, taskset_version="v2.0")
    run_path = tmp_path / "r1.json"
    run["path"] = run_path
    run_path.write_text(json.dumps(run["data"]), encoding="utf-8")
    (tmp_path / "r1.transcripts.jsonl").write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
    )

    report = af.build_report(
        results=[tmp_path],
        taskset_version="v5.0",
        cmi_gold=Path(__file__).parent / "data" / "cmi_gold.jsonl",
        pilot_audit=tmp_path / "missing.jsonl",
        rescore=True,
    )
    assert report["scope"]["result_files"] == 1
    assert report["scope"]["v5_runs"] == 0
    assert report["cross_reference"]["pilot_human_audit"]["status"] == "missing"
    assert report["outcomes"]["model_denominator"] == 2
    markdown = af.render_markdown(report)
    assert "excluded from model denominator" in markdown
    assert "No verified v5.0 benchmark rows exist yet" in markdown
    assert "infra_error is excluded from model_denominator" in json.dumps(report["outcomes"])


def test_proposals_file_contains_no_auto_applied_patches() -> None:
    text = af.render_proposals({"generated_at": "now", "candidates": []})
    assert "Nothing in this file is applied" in text
    assert "v5.1.0" in text
