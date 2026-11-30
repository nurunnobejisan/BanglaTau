from __future__ import annotations

import json
from pathlib import Path

from banglatau.tasksets import load_manifest
from banglatau.webexport import collect_results, collect_trajectories, export_web


def _write_result(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "run_id": "run-test123",
                "created_at": "2026-11-30T00:00:00+00:00",
                "taskset_version": "v2.0",
                "domain": "mfs",
                "condition": "banglish-user",
                "condition_id": "C2",
                "agent_model": "mock/perfect",
                "user_model": "mock/user",
                "cost_usd": 0.0,
                "dry_run": False,
                "aggregate": {
                    "condition": "banglish-user",
                    "domain": "mfs",
                    "n_tasks": 1,
                    "n_trials": 1,
                    "pass_hat": {"pass^1": 1.0},
                    "mean_reward": 1.0,
                    "failures": {},
                    "fidelity": {"script_match": 1.0},
                    "simulator_compliance": 1.0,
                    "mean_runtime_cmi": 1.0,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_collect_results_skips_non_result_json(tmp_path: Path) -> None:
    _write_result(tmp_path / "results" / "good.json")
    (tmp_path / "results" / "leaderboard.json").write_text("{}", encoding="utf-8")
    (tmp_path / "results" / "not-a-result.json").write_text('{"foo": 1}', encoding="utf-8")

    found = collect_results([tmp_path / "results"])
    assert len(found) == 1
    assert found[0]["run_id"] == "run-test123"


def test_collect_results_skips_invalid_dir(tmp_path: Path) -> None:
    _write_result(tmp_path / "results" / "invalid" / "bad.json")
    assert collect_results([tmp_path / "results"]) == []


def test_collect_results_skips_noncompliant_and_dry_run(tmp_path: Path) -> None:
    _write_result(tmp_path / "results" / "noncompliant.json")
    p = tmp_path / "results" / "noncompliant.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    data["simulator_noncompliant"] = True
    p.write_text(json.dumps(data), encoding="utf-8")
    assert collect_results([tmp_path / "results"]) == []

    _write_result(tmp_path / "results" / "dry.json")
    p = tmp_path / "results" / "dry.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    data["dry_run"] = True
    p.write_text(json.dumps(data), encoding="utf-8")
    assert collect_results([tmp_path / "results"]) == []


def test_collect_trajectories_caps_and_carries_meta(tmp_path: Path) -> None:
    _write_result(tmp_path / "results" / "run.json")
    tr_path = tmp_path / "results" / "run.transcripts.jsonl"
    rows = [
        {
            "task_id": f"mfs-{i:04d}",
            "trial": 0,
            "reward": 1,
            "failure_labels": [],
            "transcript": [{"role": "user", "content": "hi"}],
            "tool_log": [],
        }
        for i in range(3)
    ]
    tr_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )

    trajs = collect_trajectories([tmp_path / "results"], limit=2)
    assert len(trajs) == 2
    assert trajs[0]["domain"] == "mfs"
    assert trajs[0]["condition_id"] == "C2"
    assert trajs[0]["agent_model"] == "mock/perfect"


def test_export_web_nulls_not_fabricated(tmp_path: Path) -> None:
    out = tmp_path / "web-data.json"
    dest = export_web(paths=[tmp_path], out=out)  # no results at all
    data = json.loads(dest.read_text(encoding="utf-8"))
    assert data["models"] == []
    assert data["trajectories"] == []
    assert data["taskset"]["version"] == "v2.0"
    assert data["taskset"]["total_tasks"] == load_manifest("v2.0")["total_tasks"]
    assert "null" in data["notes"] or "fabricated" in data["notes"]
