"""Tests for the fail-closed pre-flight reproducibility gate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts import preflight_gate as pg


def _write_json(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def test_compute_cmi_manifest_counts_true_reviewed(tmp_path: Path) -> None:
    gold = tmp_path / "cmi_gold.jsonl"
    rows = [
        {"id": "1", "category": "a", "reviewed": True},
        {"id": "2", "category": "a", "reviewed": False},
        {"id": "3", "category": "b", "reviewed": False},
    ]
    gold.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    manifest = pg.compute_cmi_manifest(gold)
    assert manifest["records"] == 3
    assert manifest["reviewed_count"] == 1
    assert manifest["unreviewed_count"] == 2
    assert manifest["by_category"] == {"a": 2, "b": 1}


def test_missing_cmi_manifest_fails_closed(tmp_path: Path) -> None:
    result = pg.check_cmi_manifest(tmp_path / "missing.json")
    assert result["passed"] is False
    assert result["reasons"]
    assert "does not exist" in result["reasons"][0]


def test_cmi_manifest_must_match_and_have_zero_unreviewed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        pg,
        "compute_cmi_manifest",
        lambda: {"sha256": "sha256:abc", "records": 2, "unreviewed_count": 2},
    )
    manifest = _write_json(
        tmp_path / "cmi.json", {"sha256": "sha256:abc", "records": 2, "unreviewed_count": 2}
    )
    result = pg.check_cmi_manifest(manifest)
    assert result["passed"] is False
    assert any("unreviewed" in reason for reason in result["reasons"])


def test_cmi_manifest_passes_when_hashes_match_and_all_reviewed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        pg,
        "compute_cmi_manifest",
        lambda: {"sha256": "sha256:abc", "records": 2, "unreviewed_count": 0},
    )
    manifest = _write_json(
        tmp_path / "cmi.json", {"sha256": "sha256:abc", "records": 2, "unreviewed_count": 0}
    )
    result = pg.check_cmi_manifest(manifest)
    assert result["passed"] is True
    assert result["reasons"] == []


def test_cmi_manifest_sha_mismatch_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        pg,
        "compute_cmi_manifest",
        lambda: {"sha256": "sha256:abc", "records": 2, "unreviewed_count": 0},
    )
    manifest = _write_json(
        tmp_path / "cmi.json", {"sha256": "sha256:wrong", "records": 2, "unreviewed_count": 0}
    )
    result = pg.check_cmi_manifest(manifest)
    assert result["passed"] is False
    assert any("sha256 mismatch" in reason for reason in result["reasons"])


def test_build_pinned_config_is_never_verified(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        pg,
        "current_identity",
        lambda: {
            "package_version": "5.0.0",
            "taskset_version": "v5.0",
            "taskset_fingerprint_sha256": "sha256:abc",
            "manifest_sha256": "sha256:def",
            "judges_sha256": "j",
            "scoring_sha256": "s",
        },
    )
    pinned = pg.build_pinned_config(["qwen3.5:9b"])
    assert pinned["status"] == "proposed"
    assert pinned["status"] != "verified"


def test_pinned_config_requires_verified_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        pg,
        "current_identity",
        lambda: {
            "package_version": "5.0.0",
            "taskset_version": "v5.0",
            "taskset_fingerprint_sha256": "sha256:abc",
            "manifest_sha256": "sha256:def",
            "judges_sha256": "j",
            "scoring_sha256": "s",
        },
    )
    path = _write_json(tmp_path / "pin.json", pg.build_pinned_config(["qwen3.5:9b"]))
    result = pg.check_pinned_config(path)
    assert result["passed"] is False
    assert any("only 'verified'" in reason for reason in result["reasons"])


def test_pinned_config_passes_only_when_verified_and_matching(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        pg,
        "current_identity",
        lambda: {
            "package_version": "5.0.0",
            "taskset_version": "v5.0",
            "taskset_fingerprint_sha256": "sha256:abc",
            "manifest_sha256": "sha256:def",
            "judges_sha256": "j",
            "scoring_sha256": "s",
        },
    )
    pinned = pg.build_pinned_config([])
    pinned["status"] = "verified"
    path = _write_json(tmp_path / "pin.json", pinned)
    assert pg.check_pinned_config(path)["passed"] is True

    pinned["taskset_fingerprint_sha256"] = "sha256:other"
    path = _write_json(tmp_path / "pin.json", pinned)
    result = pg.check_pinned_config(path)
    assert result["passed"] is False
    assert any("fingerprint mismatch" in reason for reason in result["reasons"])


def test_branch_check_uses_expected_freeze_branch() -> None:
    assert pg.check_branch({"branch": pg.EXPECTED_BRANCH})["passed"] is True
    result = pg.check_branch({"branch": "main"})
    assert result["passed"] is False
    assert result["reasons"]


def _write_result(path: Path, taskset_version: str) -> Path:
    doc = {
        "run_id": "run-test-0000",
        "domain": "mfs",
        "condition": "C0",
        "condition_id": "C0",
        "taskset_version": taskset_version,
        "agent_model": "qwen3.5:9b",
        "trials": 4,
        "seed": 0,
        "aggregate": {"n_tasks": 1, "mean_reward": 0.0},
    }
    return _write_json(path, doc)


def test_pilot_config_must_use_active_taskset(tmp_path: Path) -> None:
    legacy = _write_result(tmp_path / "pilot_v2.json", "v2.0")
    result = pg.check_pilot_config([legacy])
    assert result["passed"] is False
    assert result["pilot"]["taskset_versions"] == {"v2.0": 1}

    current = _write_result(tmp_path / "pilot_v5.json", "v5.0")
    assert pg.check_pilot_config([current])["passed"] is True


def test_pilot_config_fails_when_no_results(tmp_path: Path) -> None:
    result = pg.check_pilot_config([])
    assert result["passed"] is False
    assert "no pilot result files found" in result["reasons"][0]


def test_full_gate_fails_closed_on_unreviewed_cmi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        pg,
        "compute_cmi_manifest",
        lambda: {"sha256": "sha256:abc", "records": 60, "unreviewed_count": 60},
    )
    report = pg.run_gate(pilot_results=None)
    assert report["gate_passed"] is False
    assert report["blocking"]
    assert "cmi_gold_manifest" in report["checks"]
    assert report["checks"]["cmi_gold_manifest"]["passed"] is False
