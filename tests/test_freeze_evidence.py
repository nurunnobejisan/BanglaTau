"""Tests for the evidence bundle assembler (scripts/freeze_evidence.py)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from scripts import freeze_evidence as fe


def _run(tmp_path: Path, rows: list[dict[str, Any]], **data_over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "run_id": "run-test-0002",
        "domain": "mfs",
        "condition": "C0",
        "condition_id": "C0",
        "agent_model": "qwen3.5:9b",
        "taskset_version": "v5.0",
        "trials": 4,
        "infra_retries": 2,
        "duration_s": 10.0,
        "cost_usd": 0.01,
        "aggregate": {"n_tasks": 2},
    }
    data.update(data_over)
    return {"path": tmp_path / "r1.json", "data": data, "rows": rows}


def _cell() -> dict[str, Any]:
    return {
        "model": "qwen3.5:9b",
        "domain": "mfs",
        "condition": "C0",
        "taskset_version": "v5.0",
        "n_tasks": 2,
        "trials": 4,
        "episodes": 6,
        "granularity": "transcript",
        "pass_at_1": 0.75,
        "pass_hat": {"pass^1": 0.75, "pass^2": 0.5, "pass^3": 1.0, "pass^4": 1.0},
        "ci95": {"mean": 0.75, "low": 0.25, "high": 0.95, "n": 1000},
        "failures": {"task": 1, "fidelity": 0, "unlabeled": 0, "infra": 1},
        "infra_retries": 2,
        "duration_s": 10.0,
        "cost_usd": 0.01,
        "source": "results/ablation-normalized/r1.json",
    }


def test_cell_from_transcript_separates_infra_from_model_metrics(tmp_path: Path) -> None:
    rows = [
        {"task_id": "t1", "reward": 1, "failure_labels": []},
        {"task_id": "t1", "reward": 1, "failure_labels": []},
        {"task_id": "t1", "reward": 1, "failure_labels": []},
        {"task_id": "t1", "reward": 1, "failure_labels": []},
        {"task_id": "t2", "reward": 1, "failure_labels": []},
        {"task_id": "t2", "reward": 0, "failure_labels": ["wrong_tool"]},
        {"task_id": "t3", "reward": 0, "failure_labels": ["infra_error"], "infra_error": True},
    ]
    cell = fe._cell_from_run(_run(tmp_path, rows))
    assert cell["episodes"] == 6
    assert cell["granularity"] == "transcript"
    assert cell["failures"]["infra"] == 1
    assert cell["failures"]["task"] == 1
    assert cell["pass_at_1"] == pytest.approx(0.75)
    assert cell["pass_hat"]["pass^1"] == pytest.approx(0.75)
    assert cell["pass_hat"]["pass^2"] == pytest.approx(0.5)
    assert cell["pass_hat"]["pass^3"] == pytest.approx(1.0)
    assert cell["pass_hat"]["pass^4"] == pytest.approx(1.0)
    assert cell["ci95"] is not None
    assert cell["ci95"]["low"] <= cell["ci95"]["high"]


def test_cell_from_aggregate_keeps_infra_separate(tmp_path: Path) -> None:
    cell = fe._cell_from_run(
        _run(
            tmp_path,
            rows=[],
            trials=4,
            infra_errors=2,
            aggregate={
                "n_tasks": 2,
                "mean_reward": 0.5,
                "failures": {
                    "wrong_tool": 1,
                    "wrong_language": 0,
                    "missing_output": 0,
                    "policy_violation": 0,
                    "premature_end": 0,
                    "step_limit": 0,
                    "budget_abort": 0,
                    "security_gate": 0,
                    "PARTIAL_ROLLBACK_FAIL": 0,
                    "PROMPT_INJECTED": 0,
                },
            },
        )
    )
    assert cell["episodes"] == 6
    assert cell["failures"]["infra"] == 2
    assert cell["failures"]["task"] == 1


def test_build_cells_groups_by_model_domain_condition(tmp_path: Path) -> None:
    current = _run(tmp_path, rows=[], taskset_version="v5.0")
    current["path"] = tmp_path / "r5.json"
    legacy = _run(tmp_path, rows=[], taskset_version="v2.0")
    legacy["path"] = tmp_path / "r2.json"
    cells = fe.build_cells([current, legacy], "v5.0")
    assert list(cells) == ["qwen3.5:9b"]
    assert list(cells["qwen3.5:9b"]) == ["mfs"]
    assert list(cells["qwen3.5:9b"]["mfs"]) == ["C0"]
    assert fe.build_cells([current, legacy], "v2.0")["qwen3.5:9b"]["mfs"]["C0"]["taskset_version"] == "v2.0"


def test_quarantine_flags_train_provenance_runs(tmp_path: Path) -> None:
    trained = _run(tmp_path, rows=[], taskset_version="v5.0")
    trained["data"] = {
        **trained["data"],
        "train_dataset_version": "v3.4.0",
        "eval_split": "validation",
        "base_model_digest": "sha256:deadbeef",
    }
    held_out = _run(tmp_path, rows=[], taskset_version="v5.0")
    held_out["data"] = {
        **held_out["data"],
        "train_dataset_version": "v3.4.0",
        "eval_split": "held_out_test",
        "base_model_digest": "sha256:deadbeef",
    }
    quarantined = fe.quarantine_train_artifacts([trained, held_out])
    assert len(quarantined) == 1
    assert quarantined[0]["eval_split"] == "validation"
    assert quarantined[0]["reason"]


def test_build_summary_status_is_not_run_without_verified_cells() -> None:
    summary = fe.build_summary(
        verified_cells={},
        pilot_cells={},
        gate={"gate_passed": False, "blocking": ["cmi_gold_manifest: unreviewed"]},
        models_expected=["qwen3.5:9b", "qwen2.5:7b", "gemma2:9b", "llama3.1:8b", "mistral:7b"],
        leakage=None,
    )
    assert summary["status"] == "not_run"
    assert summary["matrix_expectation"]["expected_cells"] == 80
    assert summary["matrix_expectation"]["completed_cells"] == 0
    assert summary["held_out_eval"]["status"] == "not_run"
    assert summary["held_out_eval"]["leakage_detected"] is None


def test_build_summary_partial_when_only_some_cells_verified() -> None:
    summary = fe.build_summary(
        verified_cells={"qwen3.5:9b": {"mfs": {"C0": _cell()}}},
        pilot_cells={},
        gate={"gate_passed": False, "blocking": []},
        models_expected=["qwen3.5:9b"],
        leakage={"leakage_detected": False},
    )
    assert summary["status"] == "partial"
    assert summary["matrix_expectation"]["expected_cells"] == 16
    assert summary["matrix_expectation"]["completed_cells"] == 1


def test_render_csv_marks_pilot_split_separately() -> None:
    summary = fe.build_summary(
        verified_cells={"qwen3.5:9b": {"mfs": {"C0": _cell()}}},
        pilot_cells={"qwen3.5:9b": {"mfs": {"C0": {**_cell(), "pass_at_1": 0.1, "source": "pilot"}}}},
        gate={"gate_passed": False, "blocking": []},
        models_expected=["qwen3.5:9b"],
        leakage=None,
    )
    text = fe.render_csv(summary)
    lines = [line for line in text.splitlines() if line.strip()]
    header = lines[0].split(",")
    assert "split" in header
    assert "pass@1" in header
    assert any("pass^1" in cell for cell in header)
    assert any("ci95_low" in cell for cell in header)
    v5_rows = [line for line in lines if line.startswith("v5.0,")]
    pilot_rows = [line for line in lines if line.startswith("pilot_v2.0,")]
    assert v5_rows and pilot_rows
    assert len(v5_rows) == 1
    assert len(pilot_rows) == 1


def test_render_paper_tables_uses_not_run_data_marker() -> None:
    summary = fe.build_summary(
        verified_cells={},
        pilot_cells={},
        gate={"gate_passed": False, "blocking": []},
        models_expected=["qwen3.5:9b"],
        leakage=None,
    )
    text = fe.render_paper_tables(summary)
    assert "\\begin{tabular}" in text
    assert "\\nodata" in text
    assert "0.000" not in text


def test_render_reproduce_script_is_offline_and_gated() -> None:
    text = fe.render_reproduce()
    assert "sha256sum -c CHECKSUMS.sha256" in text
    assert "banglatau verify-taskset" in text
    assert "banglatau oracle --all" in text
    assert "analyze_failures.py" in text
    assert "Publishing (PyPI" in text


def test_write_checksums_is_deterministic(tmp_path: Path) -> None:
    (tmp_path / "a.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "b.json").write_text("{}\n", encoding="utf-8")
    first = fe.write_checksums(tmp_path)
    second = fe.write_checksums(tmp_path)
    assert first == second
    text = first.read_text(encoding="utf-8")
    assert str(Path("a.json")) in text
    assert str(Path("b.json")) in text


def test_render_leaderboard_honours_empty_state() -> None:
    summary = fe.build_summary(
        verified_cells={},
        pilot_cells={},
        gate={"gate_passed": False, "blocking": []},
        models_expected=["qwen3.5:9b"],
        leakage=None,
    )
    text = fe.render_leaderboard(summary)
    assert "No verified v5.0.0 results yet" in text
    assert "Pending" in text


def test_build_manifest_records_gate_and_leakage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        fe,
        "current_identity",
        lambda: {
            "taskset_version": "v5.0",
            "taskset_fingerprint_sha256": "sha256:abc",
            "manifest_sha256": "sha256:def",
            "package_version": "5.0.0",
            "judges_sha256": "j",
            "scoring_sha256": "s",
        },
    )
    manifest = fe.build_manifest(
        runs=[],
        taskset_version="v5.0",
        gate={"gate_passed": False, "blocking": ["cmi_gold_manifest: unreviewed"]},
        leakage_path=Path("/tmp/leakage_report.json"),
        cmi_manifest_path=Path("/tmp/cmi_manifest.json"),
    )
    assert manifest["taskset_version"] == "v5.0"
    assert manifest["gate"]["gate_passed"] is False
    assert manifest["matrix"] is not None
    assert manifest["budget_usd"] == 0.0
    assert manifest["quarantined_artifacts"] == []


def test_collect_model_digests_merges_metadata_and_live_ollama(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fe, "ollama_digests", lambda: {"qwen3.5:9b": "sha256:deadbeef", "gemma2:9b": "sha256:cafe"})
    run = {
        "path": tmp_path / "r.json",
        "data": {"agent_model": "ollama_chat/qwen3.5:9b", "agent_model_digest": "sha256:aaaa"},
        "rows": [],
    }
    models = fe.collect_model_digests([run])
    by_name = {entry["name"]: entry for entry in models}
    assert by_name["qwen3.5:9b"]["digest"] == ["sha256:aaaa", "sha256:deadbeef"]
    assert sorted(by_name) == ["gemma2:9b", "qwen3.5:9b"]
