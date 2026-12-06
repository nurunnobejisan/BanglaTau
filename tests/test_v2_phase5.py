"""Tests for v2.0 Phase 5: paper artifact generation and Hugging Face export sync."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from banglatau.cli import main as cli_main
from banglatau.runner import RunConfig, run_experiment
from banglatau.tasksets import load_manifest


def test_build_paper_artifacts_empty_and_populated(tmp_path: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.build_paper_artifacts import build_paper_artifacts

    res_dir = tmp_path / "results"
    out_dir = tmp_path / "paper_gen"
    res_dir.mkdir()

    empty_m = build_paper_artifacts(res_dir, out_dir)
    assert empty_m["status"] == "empty"
    assert (out_dir / "manifest.json").exists()
    assert not (out_dir / "condition_degradation.svg").exists()

    r0 = run_experiment(
        RunConfig(domain="mfs", condition="C0", agent="mock/perfect", user="mock/user", trials=1, limit=2),
        out=res_dir / "real_c0.json",
    )
    (res_dir / "real_c0.json").write_text(
        json.dumps({**r0, "dry_run": False, "agent_model": "ollama/qwen2.5:7b"}),
        encoding="utf-8",
    )

    from banglatau.leaderboard import build_leaderboard

    build_leaderboard(res_dir)
    ok_m = build_paper_artifacts(res_dir, out_dir)
    assert ok_m["status"] == "ok"
    assert ok_m["entries"] == 1
    assert (out_dir / "tables.md").exists()
    assert (out_dir / "tables.tex").exists()
    assert "<svg" in (out_dir / "condition_degradation.svg").read_text(encoding="utf-8")
    assert "<svg" in (out_dir / "pass_k_decay.svg").read_text(encoding="utf-8")
    assert "<svg" in (out_dir / "failure_taxonomy.svg").read_text(encoding="utf-8")


def test_hf_export_counts_match_v1_v2_and_train(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parent.parent
    v1_out = tmp_path / "hf_v1"
    v2_out = tmp_path / "hf_v2"
    all_out = tmp_path / "hf_all"
    assert cli_main(["export-hf", "--out", str(v1_out), "--taskset", "v1.0"]) == 0
    assert cli_main(["export-hf", "--out", str(v2_out), "--taskset", "v2.0"]) == 0
    assert cli_main(["export-hf", "--out", str(all_out), "--taskset", "all"]) == 0

    v1_rows = (v1_out / "tasks.jsonl").read_text(encoding="utf-8").strip().splitlines()
    v2_rows = (v2_out / "tasks.jsonl").read_text(encoding="utf-8").strip().splitlines()
    all_rows = (all_out / "tasks.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(v1_rows) == load_manifest("v1.0")["total_tasks"] == 192
    assert len(v2_rows) == load_manifest("v2.0")["total_tasks"] == 24
    assert len(all_rows) == sum(
        load_manifest(ver)["total_tasks"]
        for ver in (
            "v1.0",
            "v2.0",
            "v3.0",
            "v3.0-safe",
            "v4.0-vision",
            "v4.0-voice",
            "v4.0-chrono",
            "v4.0-org",
        )
    )

    hf_readme = (repo / "hf" / "README.md").read_text(encoding="utf-8")
    assert "192" in hf_readme
    assert "24" in hf_readme
    assert "2,560" in hf_readme
