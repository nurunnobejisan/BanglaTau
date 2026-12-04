"""Tests for spaces/app.py (no FastAPI required)."""

from __future__ import annotations

import spaces.app as app


def test_load_data_fallback() -> None:
    data = app.load_data()
    assert isinstance(data, dict)
    assert "models" in data


def test_elo_rank_basic() -> None:
    ratings = app.elo_rank(
        [
            {"a": "x", "b": "y", "winner": "a"},
            {"a": "x", "b": "y", "winner": "a"},
            {"a": "x", "b": "y", "winner": "b"},
        ]
    )
    assert set(ratings) == {"x", "y"}
    assert ratings["x"] > 1000 > ratings["y"]


def test_side_by_side_blind_hides_then_reveals() -> None:
    out = app.side_by_side_blind("a", "b", "task-1", data={"models": [], "trajectories": []})
    assert out["blind"] is True
    assert out["candidate_a"]["label"] == "A"
    assert out["candidate_b"]["label"] == "B"
    assert out["reveal"] == {"a": "a", "b": "b"}


def test_single_task_demo_oracle() -> None:
    res = app.single_task_demo("mfs-0001", domain="mfs")
    assert res["ok"] is True
    assert res["replayed_hash"] == res["expected_hash"]


def test_render_index_contains_c11_and_contamination() -> None:
    html = app.render_index({"taskset": {"version": "v5.0", "total_tasks": 352}, "contamination": {"contamination_delta": 0.0}})
    assert "BanglaTau" in html
    assert "contamination" in html.lower()
