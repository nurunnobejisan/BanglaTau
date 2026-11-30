from __future__ import annotations

import pytest
from banglatau.schema import Task, load_tasks, validate_tasks
from banglatau.tasksets import load_manifest


def test_validate_tasks_all():
    result = validate_tasks()
    assert set(result) == {"mfs", "fcommerce", "bank", "telecom"}
    total = sum(len(v) for v in result.values())
    manifest = load_manifest("v1.0")
    assert total == manifest["total_tasks"]


def test_load_tasks_mfs_count():
    tasks = load_tasks("mfs")
    assert len(tasks) == load_manifest("v1.0")["per_domain_counts"]["mfs"]


def test_task_id_format():
    tasks = load_tasks("mfs")
    for t in tasks:
        assert t.id.startswith("mfs-")
        assert len(t.id.split("-")[1]) >= 4


def test_task_difficulties_present():
    tasks = load_tasks("mfs")
    diffs = {t.difficulty for t in tasks}
    assert diffs <= {"easy", "hard", "refusal"}


def test_task_hash_format():
    tasks = load_tasks("mfs")
    for t in tasks:
        assert t.final_db_hash.startswith("sha256:")
        assert len(t.final_db_hash) == 7 + 64


def test_task_invalid_id():
    with pytest.raises(ValueError):
        Task.model_validate(
            {
                "id": "bad",
                "domain": "mfs",
                "user": {
                    "persona": "p",
                    "address_form": "tumi",
                    "script": "bangla",
                    "noise": "low",
                    "instructions": "x",
                },
                "final_db_hash": "sha256:" + "0" * 64,
            }
        )


def test_task_extra_forbidden():
    with pytest.raises(ValueError):
        Task.model_validate(
            {
                "id": "mfs-0001",
                "domain": "mfs",
                "user": {
                    "persona": "p",
                    "address_form": "tumi",
                    "script": "bangla",
                    "noise": "low",
                    "instructions": "x",
                    "extra": 1,
                },
                "final_db_hash": "sha256:" + "0" * 64,
            }
        )


def test_load_tasks_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_tasks("nope", root=tmp_path)


def test_task_required_outputs_nonempty():
    with pytest.raises(ValueError):
        Task.model_validate(
            {
                "id": "mfs-0001",
                "domain": "mfs",
                "user": {
                    "persona": "p",
                    "address_form": "tumi",
                    "script": "bangla",
                    "noise": "low",
                    "instructions": "x",
                },
                "required_outputs": [""],
                "final_db_hash": "sha256:" + "0" * 64,
            }
        )
