"""Tests for v3.0 Phase 6: manifests, HF export, submission validator, and v3 leaderboard UI."""

from __future__ import annotations

import json
from pathlib import Path

from banglatau.cli import main
from banglatau.leaderboard import build_data_bundle, build_leaderboard, write_site
from banglatau.runner import RunConfig, run_experiment
from banglatau.tasksets import load_manifest, verify_taskset

ROOT = Path(__file__).resolve().parent.parent


def test_all_frozen_taskset_manifests_verify() -> None:
    expected = {"v1.0": 192, "v2.0": 24, "v3.0": 124, "v3.0-safe": 44}
    for ver, count in expected.items():
        manifest = load_manifest(ver)
        assert manifest["total_tasks"] == count
        res = verify_taskset(ver)
        assert res["ok"] is True, f"{ver} failed: {res['errors']}"
        assert res["total_tasks"] == count


def test_export_hf_all_includes_v3_splits(tmp_path: Path) -> None:
    out = tmp_path / "hf_all"
    rc = main(["export-hf", "--out", str(out), "--taskset", "all"])
    assert rc == 0
    lines = [line for line in (out / "tasks.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 192 + 24 + 124 + 44 + 30 + 24 + 24 + 24


def test_v3_leaderboard_bundle_tracks_and_tabs(tmp_path: Path) -> None:
    res_dir = tmp_path / "results"
    site_dir = tmp_path / "site"
    data_out = tmp_path / "data.json"
    res_dir.mkdir()

    # Empty state check preserves tabs & badges cleanly
    build_leaderboard(res_dir)
    idx = write_site(res_dir, site_dir, data_out=data_out)
    html_text = idx.read_text(encoding="utf-8")
    assert "Dual-Control &amp; Cross-Domain (v3.0)" in html_text
    assert "Safety (BanglaTau-Safe)" in html_text

    # Populate core + v3 entries (C0 guarantees mock/user compliance)
    r_core = run_experiment(
        RunConfig(domain="mfs", condition="C0", agent="mock/perfect", user="mock/user", limit=2),
        out=res_dir / "c.json",
    )
    r_v3 = run_experiment(
        RunConfig(domain="logistics", condition="C0", agent="mock/perfect", user="mock/user", limit=2),
        out=res_dir / "v3.json",
    )
    (res_dir / "c.json").write_text(
        json.dumps({**r_core, "dry_run": False, "simulator_noncompliant": False, "agent_model": "ollama/qwen2.5:7b"}),
        encoding="utf-8",
    )
    (res_dir / "v3.json").write_text(
        json.dumps({**r_v3, "dry_run": False, "simulator_noncompliant": False, "agent_model": "ollama/qwen2.5:7b"}),
        encoding="utf-8",
    )
    build_leaderboard(res_dir)
    bundle = build_data_bundle(res_dir)
    assert {
        "v1.0",
        "v2.0",
        "v3.0",
        "v3.0-safe",
        "v4.0-vision",
        "v4.0-voice",
        "v4.0-chrono",
        "v4.0-org",
    }.issubset(set(bundle["tasksets"].keys()))
    tracks = {e["domain"]: e["track"] for e in bundle["entries"]}
    assert tracks["mfs"] == "core"
    assert tracks["logistics"] == "v3"


def test_submission_validator_workflow_present() -> None:
    wf = ROOT / ".github" / "workflows" / "validate-submission.yml"
    assert wf.exists()
    text = wf.read_text(encoding="utf-8")
    assert "verify-taskset v3.0" in text
    assert "_validate_provenance" in text
