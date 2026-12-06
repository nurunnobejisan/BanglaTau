"""Tests for v4.0 Phase 6: init-domain scaffolding, Pareto chart, manifests & SDK packaging."""

from __future__ import annotations

from pathlib import Path

from banglatau.cli import main
from banglatau.leaderboard import build_leaderboard, write_site
from banglatau.oracle import run_oracle
from banglatau.tasksets import verify_taskset

ROOT = Path(__file__).resolve().parent.parent


def test_init_domain_creates_oracle_passing_starter_domain(tmp_path: Path) -> None:
    rc = main(["init-domain", "ride_share", "--out", str(tmp_path)])
    assert rc == 0
    dom_dir = tmp_path / "ride_share"
    for fname in ("db.json", "tools.py", "policy.en.md", "policy.bn.md", "tasks.jsonl"):
        assert (dom_dir / fname).exists()
    rep = run_oracle("ride_share", root=tmp_path)
    assert len(rep) == 1
    assert rep[0].ok is True


def test_all_8_frozen_manifests_verify_and_py_typed_exists() -> None:
    expected = {
        "v1.0": 192,
        "v2.0": 24,
        "v3.0": 124,
        "v3.0-safe": 44,
        "v4.0-vision": 30,
        "v4.0-voice": 24,
        "v4.0-chrono": 24,
        "v4.0-org": 24,
    }
    for ver, count in expected.items():
        res = verify_taskset(ver)
        assert res["ok"] is True, f"{ver} failed: {res['errors']}"
        assert res["total_tasks"] == count
    assert (ROOT / "banglatau" / "py.typed").exists()


def test_v4_leaderboard_includes_pareto_and_track_tabs(tmp_path: Path) -> None:
    res_dir = tmp_path / "results"
    site_dir = tmp_path / "site"
    data_out = tmp_path / "data.json"
    res_dir.mkdir()
    build_leaderboard(res_dir)
    idx = write_site(res_dir, site_dir, data_out=data_out)
    html_text = idx.read_text(encoding="utf-8")
    assert "pareto-chart" in html_text
    assert "Vision (C7)" in html_text
    assert "Voice (C8)" in html_text
    assert "Chrono" in html_text
    assert "Org" in html_text
