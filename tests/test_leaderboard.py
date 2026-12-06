from __future__ import annotations

import json
from pathlib import Path

from banglatau.leaderboard import (
    _fmt,
    build_leaderboard,
    collect_results,
    load_leaderboard,
    render_markdown,
    write_leaderboard,
)


def test_render_markdown_empty():
    md = render_markdown([])
    assert "No verified results yet" in md


def test_collect_results_empty(tmp_path):
    assert collect_results(tmp_path) == []


def test_build_leaderboard_empty(tmp_path):
    entries = build_leaderboard(tmp_path)
    assert entries == []
    assert (tmp_path / "leaderboard.json").exists()


def test_collect_results_skips_dry_run(tmp_path):
    # dry run file
    (tmp_path / "dry.json").write_text(
        json.dumps(
            {
                "run_id": "r1",
                "created_at": "2026-01-01",
                "domain": "mfs",
                "condition": "banglish-user",
                "agent_model": "mock",
                "aggregate": {
                    "n_tasks": 1,
                    "pass_hat": {"pass^1": 1.0},
                    "mean_reward": 1.0,
                    "fidelity": {},
                    "failures": {},
                },
                "dry_run": True,
            }
        )
    )
    assert collect_results(tmp_path) == []


def test_collect_results_real(tmp_path):
    (tmp_path / "real.json").write_text(
        json.dumps(
            {
                "run_id": "r2",
                "created_at": "2026-01-01",
                "domain": "mfs",
                "condition": "banglish-user",
                "condition_id": "C2",
                "agent_model": "mock",
                "user_model": "mock",
                "trials": 1,
                "aggregate": {
                    "n_tasks": 1,
                    "pass_hat": {"pass^1": 1.0},
                    "mean_reward": 1.0,
                    "fidelity": {},
                    "failures": {},
                },
                "dry_run": False,
                "cost_usd": 0.0,
            }
        )
    )
    entries = collect_results(tmp_path)
    assert len(entries) == 1
    assert entries[0].model == "mock"


def test_render_markdown_with_rows():
    md = render_markdown(
        [
            {
                "model": "m",
                "user_model": "u",
                "condition": "C2",
                "domain": "mfs",
                "pass_hat": {"pass^1": 1.0, "pass^2": 0.5},
                "mean_reward": 1.0,
                "fidelity": {"script_match": 0.9},
                "n_tasks": 57,
                "created_at": "2026-01-01",
            }
        ]
    )
    assert "m" in md
    assert "pass^1" in md or "pass^1" in md.lower()


def test_collect_results_nonexistent_dir(tmp_path):
    assert collect_results(tmp_path / "nope") == []


def test_collect_results_skips_bad_json(tmp_path):
    (tmp_path / "bad.json").write_text("{not json")
    (tmp_path / "lb.json").write_text('{"entries":[]}')
    assert collect_results(tmp_path) == []


def test_collect_results_skips_non_dict(tmp_path):
    (tmp_path / "arr.json").write_text("[1,2,3]")
    assert collect_results(tmp_path) == []


def test_collect_results_skips_missing_keys(tmp_path):
    (tmp_path / "incomplete.json").write_text(json.dumps({"run_id": "x"}))
    assert collect_results(tmp_path) == []


def test_collect_results_skips_bad_aggregate(tmp_path):
    (tmp_path / "badagg.json").write_text(
        json.dumps(
            {
                "run_id": "r",
                "created_at": "2026",
                "domain": "mfs",
                "condition": "C2",
                "agent_model": "m",
                "aggregate": "not-a-dict",
                "dry_run": False,
            }
        )
    )
    assert collect_results(tmp_path) == []


def test_entry_from_result_condition_fallback(tmp_path):
    (tmp_path / "r.json").write_text(
        json.dumps(
            {
                "run_id": "r3",
                "created_at": "2026-01-01",
                "domain": "mfs",
                "condition": "banglish-user",
                "agent_model": "mock",
                "trials": 2,
                "cost_usd": 1.5,
                "aggregate": {
                    "n_tasks": 2,
                    "pass_hat": {"pass^1": 0.5},
                    "mean_reward": 0.5,
                    "fidelity": None,
                    "failures": None,
                },
                "dry_run": False,
            }
        )
    )
    entries = collect_results(tmp_path)
    assert len(entries) == 1
    e = entries[0]
    assert e.trials == 2
    assert e.cost_usd == 1.5
    assert e.fidelity == {}
    assert e.failures == {}
    d = e.as_dict()
    assert "extra" in d


def test_load_leaderboard_missing(tmp_path):
    assert load_leaderboard(tmp_path) == []


def test_load_leaderboard_valid(tmp_path):
    (tmp_path / "leaderboard.json").write_text(json.dumps({"entries": [{"model": "m"}]}))
    rows = load_leaderboard(tmp_path)
    assert rows == [{"model": "m"}]


def test_write_leaderboard(tmp_path):
    p = write_leaderboard(tmp_path)
    assert p.exists()
    assert "No verified results yet" in p.read_text()


def test_fmt_non_numeric():
    assert _fmt("abc") == "abc"
    assert _fmt(None) == "—"


def test_pass1_property():
    from banglatau.leaderboard import LeaderboardEntry

    e = LeaderboardEntry(
        model="m",
        user_model="u",
        condition="C2",
        domain="mfs",
        pass_hat={},
        mean_reward=0.0,
        fidelity={},
        failures={},
        trials=1,
        n_tasks=0,
        run_id="r",
        created_at="2026",
    )
    assert e.pass1 == 0.0


def test_render_html_empty_and_populated(tmp_path):
    from banglatau.leaderboard import render_html, write_site

    empty_html = render_html([], generated_at="2026-12-06 00:00 UTC")
    assert "No verified results yet" in empty_html
    assert "./leaderboard.json" in empty_html

    res_dir = tmp_path / "results"
    site_dir = tmp_path / "site"
    res_dir.mkdir()
    index = write_site(res_dir, site_dir, data_out=tmp_path / "banglatau-data.json")
    assert index.exists()
    assert (site_dir / ".nojekyll").exists()
    assert (site_dir / "leaderboard.json").exists()

    pop_rows = [
        {
            "model": "ollama/qwen2.5:7b",
            "user_model": "ollama/qwen2.5:7b",
            "condition": "C0",
            "domain": "mfs",
            "pass_hat": {"pass^1": 0.75, "pass^2": 0.6, "pass^3": 0.5},
            "fidelity": {"script_match": 0.95},
            "n_tasks": 60,
            "cost_usd": 0.0,
            "created_at": "2026-12-06T00:00:00Z",
        },
        {
            "model": "ollama/qwen2.5:7b",
            "user_model": "ollama/qwen2.5:7b",
            "condition": "C2",
            "domain": "mfs",
            "pass_hat": {"pass^1": 0.55, "pass^2": 0.4, "pass^3": 0.3},
            "fidelity": {"script_match": 0.90},
            "n_tasks": 60,
            "cost_usd": 0.0,
            "created_at": "2026-12-06T00:00:00Z",
        },
    ]
    pop_html = render_html(pop_rows, generated_at="2026-12-06 00:00 UTC")
    assert "ollama/qwen2.5:7b" in pop_html
    assert '"delta_vs_c0": -0.2' in pop_html
    assert "-0.200" in render_markdown(pop_rows)


def test_baseline_matrix_dry_run_plan(capsys):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.run_baseline_matrix import main as matrix_main

    rc = matrix_main(["--agent", "ollama/qwen2.5:7b", "--domains", "mfs,bank"])
    assert rc == 0
    out = capsys.readouterr().out
    assert '"total_episodes": 412' in out
    assert '"dry_run_only"' in out
