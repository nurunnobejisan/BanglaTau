"""Tests for v2.0 Phase 4: bilingual interactive leaderboard bundle & trajectory replay."""

from __future__ import annotations

import json
from pathlib import Path

from banglatau.leaderboard import build_data_bundle, build_leaderboard, write_site
from banglatau.runner import RunConfig, run_experiment


def test_build_data_bundle_and_site_populated_and_empty(tmp_path: Path) -> None:
    res_dir = tmp_path / "results"
    site_dir = tmp_path / "site"
    data_out = tmp_path / "data" / "banglatau-data.json"
    res_dir.mkdir()

    # Empty state first
    build_leaderboard(res_dir)
    idx_empty = write_site(res_dir, site_dir, data_out=data_out)
    assert idx_empty.exists()
    assert data_out.exists()
    empty_bundle = json.loads(data_out.read_text(encoding="utf-8"))
    assert empty_bundle["schema_version"] == 2
    assert empty_bundle["entries"] == []
    assert empty_bundle["trajectories"] == []
    assert "No verified results yet" in idx_empty.read_text(encoding="utf-8")

    # Mock/dry-run file must stay excluded even in bundle
    run_experiment(
        RunConfig(domain="mfs", condition="C0", agent="mock/perfect", user="mock/user", limit=2),
        out=res_dir / "mock_c0.json",
    )
    assert build_data_bundle(res_dir)["trajectories"] == []

    # Create two verified non-dry-run results (C0 and C2) with real provenance
    r0 = run_experiment(
        RunConfig(domain="mfs", condition="C0", agent="mock/perfect", user="mock/user", trials=1, limit=2),
        out=res_dir / "real_c0.json",
    )
    r2 = run_experiment(
        RunConfig(domain="mfs", condition="C2", agent="mock/perfect", user="mock/user", trials=1, limit=2),
        out=res_dir / "real_c2.json",
    )
    (res_dir / "real_c0.json").write_text(
        json.dumps({**r0, "dry_run": False, "agent_model": "ollama/qwen2.5:7b"}),
        encoding="utf-8",
    )
    (res_dir / "real_c2.json").write_text(
        json.dumps({**r2, "dry_run": False, "agent_model": "ollama/qwen2.5:7b"}),
        encoding="utf-8",
    )

    build_leaderboard(res_dir)
    idx_pop = write_site(res_dir, site_dir, data_out=data_out)
    bundle = json.loads(data_out.read_text(encoding="utf-8"))
    assert len(bundle["entries"]) == 2
    assert bundle["heatmap"]["mfs"]["C0"] == 1.0
    assert bundle["heatmap"]["mfs"]["C2"] == 1.0
    assert len(bundle["trajectories"]) == 4  # 2 tasks x 2 conditions
    first_traj = bundle["trajectories"][0]
    assert first_traj["transcript"]
    assert first_traj["expected_db_hash"] == first_traj["actual_db_hash"]
    html_text = idx_pop.read_text(encoding="utf-8")
    assert "lang-toggle" in html_text
    assert "Trajectory Replay Viewer" in html_text
    assert "বাংলা" in html_text
