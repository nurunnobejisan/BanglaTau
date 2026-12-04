"""Tests for the held-out leakage audit (scripts/audit_train_leakage.py)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts import audit_train_leakage as at
from scripts.audit_common import load_eval_tasks


def _has_values(task: dict[str, Any]) -> bool:
    sequence = at.normalize_action_sequence(task, include_values=True)
    return any(len(part) == 3 for part in sequence)


def _write_train(root: Path, rows: list[dict[str, Any]]) -> Path:
    task_dir = root / "train" / "tasks"
    task_dir.mkdir(parents=True, exist_ok=True)
    with (task_dir / "injected.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return root / "train"


def _eval_instruction_task() -> dict[str, Any]:
    for task in load_eval_tasks("v5.0"):
        user = task.get("user") if isinstance(task.get("user"), dict) else {}
        if str(user.get("instructions") or "").strip():
            return task
    raise AssertionError("no eval task with an instruction was found")


def _eval_valued_task() -> dict[str, Any]:
    for task in load_eval_tasks("v5.0"):
        if task.get("expected_actions") and _has_values(task):
            return task
    raise AssertionError("no eval task with grounded action values was found")


def test_zero_arg_action_is_structural_not_value_level() -> None:
    task = {"expected_actions": [{"tool": "get_charges"}]}
    assert at.normalize_action_sequence(task) == (("get_charges", ()),)
    assert at.normalize_action_sequence(task, include_values=True) == (("get_charges", ()),)


def test_valued_action_carries_canonicalised_value() -> None:
    task = {"expected_actions": [{"tool": "get_balance", "args": {"account_no": "ACC-1"}}]}
    sequence = at.normalize_action_sequence(task, include_values=True)
    assert sequence[0][0] == "get_balance"
    assert sequence[0][1] == ("account_no",)
    assert sequence[0][2] == ("account_no=acc 1",)


def test_clean_train_artefacts_pass(tmp_path: Path) -> None:
    _write_train(
        tmp_path,
        [
            {
                "id": "benign-1",
                "domain": "bank",
                "user": {"instructions": "Zqz wqz qqq xxx vvv zzz qq"},
                "expected_actions": [{"tool": "unrelated_tool", "args": {"zzz": "qqq"}}],
            }
        ],
    )
    report = at.audit(train_root=tmp_path / "train")
    assert report["status"] == "audited"
    assert report["leakage_detected"] is False
    assert report["verdict"].startswith("PASS")
    assert report["checks"]["task_id_overlap"]["hit_count"] == 0


def test_injected_train_overlap_is_detected(tmp_path: Path) -> None:
    instruction_task = _eval_instruction_task()
    valued_task = _eval_valued_task()
    rows = [
        {
            "id": "leak-instr-0001",
            "domain": "bank",
            "user": {"instructions": instruction_task["user"]["instructions"]},
            "expected_actions": [],
        },
        {
            "id": "leak-tools-0001",
            "domain": "bank",
            "user": {"instructions": "Zqz wqz qqq xxx vvv zzz qq"},
            "expected_actions": valued_task["expected_actions"],
        },
    ]
    _write_train(tmp_path, rows)
    report = at.audit(train_root=tmp_path / "train")
    assert report["leakage_detected"] is True
    assert report["verdict"].startswith("LEAKAGE_DETECTED")
    assert report["checks"]["exact_instruction_overlap"]["hit_count"] >= 1
    assert report["checks"]["tool_sequence_overlap"]["hit_count"] >= 1
    assert report["checks"]["tool_sequence_overlap"]["informational_structural_hit_count"] >= 1
    assert report["eval_taskset_version"] == "v5.0"
    assert "leakage_audit_sha256" in report
    assert report["train_dataset_version"]


def test_injected_train_task_with_zero_arg_actions_only_is_not_a_leak(tmp_path: Path) -> None:
    _write_train(
        tmp_path,
        [
            {
                "id": "leak-shape-only-0001",
                "domain": "bank",
                "user": {"instructions": "Zqz wqz qqq xxx vvv zzz qq"},
                "expected_actions": [{"tool": "get_charges"}],
            }
        ],
    )
    report = at.audit(train_root=tmp_path / "train")
    assert report["leakage_detected"] is False
    assert report["checks"]["tool_sequence_overlap"]["hit_count"] == 0
