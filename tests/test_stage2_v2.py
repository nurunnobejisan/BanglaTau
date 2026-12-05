"""Stage 2 (`v2.0`) tests: quarantine rigor, provenance, blind calibration, C4–C6, v2.0 taskset, and paper artifacts."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from banglatau.annotate import (
    cohens_kappa,
    confusion_matrix,
    krippendorffs_alpha_nominal,
)
from banglatau.cli import main as cli_main
from banglatau.conditions import get_condition, list_conditions
from banglatau.domains import load_domain
from banglatau.judges import evaluate_episode_labels
from banglatau.metrics import aggregate
from banglatau.realism.surface import apply_asr_noise_bn, apply_heavy_code_switch
from banglatau.runner import RunConfig, run_episode, run_experiment
from banglatau.schema import load_tasks
from banglatau.scoring import Episode, ScoreResult, ToolCall, is_quarantined_trial, score_episode
from banglatau.tasksets import verify_taskset


def test_quarantine_excludes_infra_and_stalls_from_denominator() -> None:
    s_pass = ScoreResult("mfs-0001", 1, True, True, [], [], [])
    s_infra = ScoreResult("mfs-0001", 0, False, False, [], [], ["infra_error", "rate_limit"])
    s_stall = ScoreResult("mfs-0001", 0, False, False, [], [], ["simulator_stall"])
    assert is_quarantined_trial(s_infra.failure_labels)
    assert is_quarantined_trial(s_stall.failure_labels)
    assert not is_quarantined_trial(s_pass.failure_labels)

    agg = aggregate("banglish-user", "mfs", {"mfs-0001": [s_pass, s_infra, s_stall]})
    d = agg.as_dict()
    assert d["quarantined_trials"] == 2
    assert d["total_trials"] == 3
    assert d["quarantine_rate"] == 0.6667
    assert d["mean_reward"] == 1.0
    assert d["pass_hat"]["pass^1"] == 1.0
    assert "pass^1" in d["pass_hat_ci95"]


def test_hallucinated_number_and_infra_fault_taxonomy() -> None:
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    ep_hall = Episode(
        task=task,
        transcript=[{"role": "assistant", "content": "Your balance is 987654 BDT."}],
        tool_calls=[ToolCall(name="get_balance", args={"phone": "01000000101"}, result={"balance": 15400})],
        final_db=domain.fresh_db(),
    )
    res_hall = score_episode(task, ep_hall)
    assert "hallucinated_number" in res_hall.failure_labels

    ep_to = Episode(
        task=task,
        transcript=[],
        final_db=domain.fresh_db(),
        infra_error=True,
        infra_fault_kind="infra_timeout",
    )
    res_to = score_episode(task, ep_to)
    assert "infra_timeout" in res_to.failure_labels


def test_simulator_stall_quarantined_in_runner() -> None:
    class StallingSim:
        def reset(self, task, profile) -> None:
            pass

        def respond(self, history) -> str:
            return "   "

    domain = load_domain("mfs")
    task = domain.tasks[0]
    cond = get_condition("C1")
    from banglatau.agent import MockAgent

    ep = run_episode(task, domain, MockAgent(), StallingSim(), cond)
    res = score_episode(task, ep)
    assert "simulator_stall" in res.failure_labels
    assert is_quarantined_trial(res.failure_labels)


def test_extended_conditions_c4_c5_c6_and_provenance(tmp_path: Path) -> None:
    all_conds = list_conditions(include_extended=True)
    assert {c.id for c in all_conds} >= {"C0", "C1", "C2", "C3", "C4", "C5", "C6"}
    assert get_condition("C4").tool_desc_lang == "bn"
    assert get_condition("C4").user_dialogue == "english"
    assert get_condition("C5").surface_mode == "code_switch_heavy"
    assert get_condition("C6").surface_mode == "asr_noisy"

    cs = apply_heavy_code_switch("আমার ব্যালেন্স ১৫০০ টাকা আছে।", seed="t1")
    assert "current balance" in cs
    asr = apply_asr_noise_bn("আমার ব্যালেন্স কত টাকা আছে?", seed="t1")
    assert "?" not in asr

    for cid in ("C4", "C5", "C6"):
        out = tmp_path / f"mfs_{cid}.json"
        res = run_experiment(
            RunConfig(domain="mfs", condition=cid, trials=1, limit=2, dry_run=True),
            out=out,
        )
        assert res["git_commit_sha"] is None or len(res["git_commit_sha"]) >= 7
        assert "wall_clock_s" in res
        assert "token_usage" in res
        assert "quarantine_rate" in res
        assert res["condition_id"] == cid


def test_blind_human_annotation_export_and_calibration(tmp_path: Path) -> None:
    run_file = tmp_path / "run.json"
    run_experiment(
        RunConfig(domain="mfs", condition="C2", trials=1, limit=4, dry_run=True),
        out=run_file,
    )
    exp_dir = tmp_path / "export"
    assert (
        cli_main(["annotate", "export", "--in", str(run_file), "--out", str(exp_dir), "--max-samples", "3"])
        == 0
    )
    samples_path = exp_dir / "blind_samples.jsonl"
    rows = [json.loads(line) for line in samples_path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 3
    for r in rows:
        assert "agent_model" not in r
        pred = evaluate_episode_labels(r)
        r["human_labels"] = {
            "task_success": pred.task_success,
            "cmi_bucket": pred.cmi_bucket,
            "register_label": pred.register_label,
            "first_error_source": pred.first_error_source,
        }
    samples_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    cal_out = tmp_path / "cal.json"
    assert cli_main(["annotate", "evaluate", str(samples_path), "--out", str(cal_out)]) == 0
    report = json.loads(cal_out.read_text(encoding="utf-8"))
    assert report["status"] == "calibrated"
    assert report["annotated_items"] == 3
    assert report["dimensions"]["task_success"]["accuracy"] == 1.0

    assert cohens_kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"]) == 1.0
    assert krippendorffs_alpha_nominal([["a", "a"], ["b", "b"], ["a", "a"]]) == 1.0
    cm = confusion_matrix(["a", "b"], ["a", "a"])
    assert cm["b"]["a"] == 1


def test_v2_taskset_and_scripts_pass(tmp_path: Path) -> None:
    v2 = verify_taskset("v2.0")
    assert v2["ok"] is True, v2["errors"]
    assert v2["total_tasks"] == 36
    assert cli_main(["verify-taskset", "v1.0", "v2.0"]) == 0

    repo = Path(__file__).resolve().parent.parent
    # Baseline matrix dry-run
    proc = subprocess.run(
        [sys.executable, str(repo / "scripts" / "run_baseline_matrix.py"), "--dry-run", "--limit", "2"],
        capture_output=True,
        text=True,
        check=True,
    )
    plan_doc = json.loads(proc.stdout)
    assert plan_doc["mode"] == "dry_run"
    assert plan_doc["plan"]["total_cells"] > 0

    # Paper artifacts honest empty warning on empty dir
    empty_res = tmp_path / "empty_results"
    empty_res.mkdir()
    paper_out = tmp_path / "paper_gen"
    subprocess.run(
        [
            sys.executable,
            str(repo / "scripts" / "build_paper_artifacts.py"),
            "--results",
            str(empty_res),
            "--out-dir",
            str(paper_out),
        ],
        check=True,
    )
    assert "Honest Empty State" in (paper_out / "results_table.md").read_text(encoding="utf-8")
