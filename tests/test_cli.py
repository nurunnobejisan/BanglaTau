from __future__ import annotations

import json

from banglatau.cli import build_parser, main
from banglatau.tasksets import load_manifest


def test_parser_oracle():
    p = build_parser()
    args = p.parse_args(["oracle", "--all"])
    assert args.command == "oracle"


def test_main_oracle(capsys):
    rc = main(["oracle", "--all"])
    assert rc == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["ok"] is True


def test_main_conditions(capsys):
    rc = main(["conditions"])
    assert rc == 0


def test_main_tasks(capsys):
    rc = main(["tasks", "--domain", "mfs"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["mfs"]["total"] == load_manifest("v2.0")["per_domain_counts"]["mfs"]


def test_main_run_dry(tmp_path, capsys):
    out = tmp_path / "r.json"
    rc = main(["run", "--domain", "mfs", "--condition", "C2", "--trials", "1", "--dry-run", "--out", str(out)])
    assert rc == 0
    assert out.exists()


def test_main_score(capsys, tmp_path):
    out = tmp_path / "r.json"
    main(["run", "--domain", "mfs", "--trials", "1", "--dry-run", "--out", str(out)])
    capsys.readouterr()
    rc = main(["score", str(out)])
    assert rc == 0


def test_main_export_hf(tmp_path, capsys):
    out = tmp_path / "hf"
    rc = main(["export-hf", "--out", str(out)])
    assert rc == 0
    assert (out / "tasks.jsonl").exists()


def test_main_leaderboard_show(capsys):
    rc = main(["leaderboard", "show"])
    assert rc == 0


def test_main_version(capsys):
    import pytest
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0


def test_main_oracle_single_domain(capsys):
    rc = main(["oracle", "--domain", "mfs"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["domain"] == "mfs"
    assert data["total"] == load_manifest("v2.0")["per_domain_counts"]["mfs"]


def test_main_score_missing(capsys, tmp_path):
    rc = main(["score", str(tmp_path / "nope.json")])
    assert rc == 2


def test_main_score_invalid_json(capsys, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    rc = main(["score", str(bad)])
    assert rc == 2
    assert "invalid result file" in capsys.readouterr().err


def test_main_score_non_object_json(capsys, tmp_path):
    bad = tmp_path / "list.json"
    bad.write_text("[]", encoding="utf-8")
    rc = main(["score", str(bad)])
    assert rc == 2
    assert "must contain a JSON object" in capsys.readouterr().err


def test_main_score_per_task(capsys, tmp_path):
    out = tmp_path / "r.json"
    main(["run", "--domain", "mfs", "--trials", "1", "--dry-run", "--out", str(out)])
    capsys.readouterr()
    rc = main(["score", str(out), "--per-task"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert "tasks" in data


def test_main_leaderboard_build(capsys, tmp_path, monkeypatch):
    # never touch the repo's real results/ dir from a test; the seed result is
    # provenance-rejected (no manifest sha) so the build yields an empty board
    from banglatau import leaderboard as lb_mod

    monkeypatch.setattr(lb_mod, "results_dir", lambda: tmp_path)
    (tmp_path / "seed.json").write_text(
        json.dumps(
            {
                "run_id": "run-seed",
                "created_at": "2026-11-30T00:00:00+00:00",
                "taskset_version": "v2.0",
                "domain": "mfs",
                "condition": "banglish-user",
                "condition_id": "C2",
                "agent_model": "mock/perfect",
                "user_model": "mock/user",
                "dry_run": False,
                "aggregate": {
                    "n_tasks": 1,
                    "n_trials": 1,
                    "pass_hat": {"pass^1": 1.0},
                    "mean_reward": 1.0,
                    "failures": {},
                    "fidelity": {},
                    "simulator_compliance": 1.0,
                },
            }
        ),
        encoding="utf-8",
    )
    rc = main(["leaderboard", "build"])
    assert rc == 0
    cache = json.loads((tmp_path / "leaderboard.json").read_text(encoding="utf-8"))
    assert cache["entries"] == []
    assert cache["rejected"]
    assert (tmp_path / "LEADERBOARD.md").exists()
