from __future__ import annotations

import json
from pathlib import Path

from banglatau.realism.fingerprint import condition_fingerprint_sha256
from banglatau.report import build_report, render_report, write_report
from banglatau.tasksets import _manifest_path, sha256_file


def _valid_result(
    tmp_path: Path,
    name: str,
    *,
    domain: str = "mfs",
    condition: str = "C2",
    tasks: dict | None = None,
    noncompliant: bool = False,
) -> Path:
    mpath = _manifest_path("v2.0")
    data = {
        "run_id": f"run-{name}",
        "created_at": "2026-01-01T00:00:00+00:00",
        "taskset_version": "v2.0",
        "manifest_sha256": sha256_file(mpath),
        "condition_fingerprint_sha256": condition_fingerprint_sha256(),
        "domain": domain,
        "condition": condition,
        "condition_id": condition,
        "agent_model": "ollama_chat/qwen3.5:9b",
        "user_model": "ollama_chat/qwen3.5:9b",
        "trials": 2,
        "cost_usd": 0.0,
        "simulator_compliance": 0.5 if noncompliant else 1.0,
        "simulator_noncompliant": noncompliant,
        "infra_errors": 0,
        "dry_run": False,
        "aggregate": {
            "n_tasks": len(tasks or {}),
            "pass_hat": {"pass^1": 0.5},
            "mean_reward": 0.5,
            "mean_episode_s": 12.5,
            "fidelity": {},
            "failures": {"wrong_args": 1},
        },
        "tasks": tasks or {},
    }
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_report_counts_failures(tmp_path):
    tasks = {
        "mfs-001": [
            {"task_id": "mfs-001", "reward": 0, "failure_labels": ["wrong_args"]},
            {"task_id": "mfs-001", "reward": 1, "failure_labels": []},
        ],
        "mfs-002": [
            {"task_id": "mfs-002", "reward": 0, "failure_labels": ["missing_output", "wrong_args"]},
            {"task_id": "mfs-002", "reward": 0, "failure_labels": ["missing_output"]},
        ],
    }
    _valid_result(tmp_path, "mfs_C2.json", tasks=tasks)
    report = build_report(tmp_path)
    assert report["failure_totals"] == {"wrong_args": 2, "missing_output": 2}
    assert report["rejected"] == []
    assert report["cells"][0]["mean_episode_s"] == 12.5

    md = render_report(tmp_path)
    assert "`wrong_args` | 2" in md
    assert "| mfs | C2 |" in md
    assert "mfs-001" in md and "mfs-002" in md
    # passing trials are never listed as failing episodes
    assert md.count("mfs-001") == 1


def test_report_lists_rejected_files(tmp_path):
    _valid_result(tmp_path, "mfs_C3.json", noncompliant=True)
    _valid_result(tmp_path, "mfs_C2.json")
    report = build_report(tmp_path)
    assert len(report["rejected"]) == 1
    assert report["rejected"][0]["reason"] == "simulator_noncompliant"
    # the noncompliant cell is excluded from the summary rows
    assert [c["condition"] for c in report["cells"]] == ["C2"]
    md = render_report(tmp_path)
    assert "Rejected / quarantined" in md and "mfs_C3.json" in md


def test_write_report(tmp_path):
    _valid_result(tmp_path, "bank_C0.json")
    out = write_report(tmp_path)
    assert out == tmp_path / "REPORT.md"
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# BanglaTau Failure-Breakdown Report")
    assert "Cell summary" in text and "Failure taxonomy" in text


def test_write_report_explicit_out(tmp_path):
    _valid_result(tmp_path, "telecom_C1.json")
    out = tmp_path / "elsewhere" / "custom.md"
    written = write_report(tmp_path, out=out)
    assert written == out and out.exists()


def test_report_empty_dir(tmp_path):
    report = build_report(tmp_path)
    assert report["cells"] == [] and report["failure_totals"] == {}
    md = render_report(tmp_path)
    assert "No failures recorded" in md
