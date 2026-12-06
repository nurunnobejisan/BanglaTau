"""Tests for v2.0 Phase 2: blind annotation export, kappa/alpha calibration, and leakage audit."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from banglatau.annotate import (
    cohens_kappa,
    confusion_matrix,
    evaluate_annotations,
    export_blind_sample,
    krippendorffs_alpha,
)
from banglatau.cli import main as cli_main
from banglatau.runner import RunConfig, run_experiment


def test_cohens_kappa_and_krippendorffs_alpha() -> None:
    assert cohens_kappa(["1", "0", "1", "0"], ["1", "0", "1", "0"]) == 1.0
    assert cohens_kappa(["1", "1", "0", "0"], ["1", "0", "1", "0"]) == 0.0
    assert krippendorffs_alpha([["1", "1"], ["0", "0"], ["1", "1", "1"]]) == 1.0
    assert krippendorffs_alpha([["a", "b", None], ["b", "a"]]) < 0.0
    cm = confusion_matrix(["1", "0", "1"], ["1", "1", "0"])
    assert cm["1"]["1"] == 1
    assert cm["0"]["1"] == 1
    assert cm["1"]["0"] == 1


def test_annotate_export_and_evaluate_roundtrip(tmp_path: Path) -> None:
    res_dir = tmp_path / "results"
    res_dir.mkdir()
    for dom in ("mfs", "bank"):
        for cond in ("C0", "C2"):
            run_experiment(
                RunConfig(
                    domain=dom,
                    condition=cond,
                    agent="mock/perfect",
                    user="mock/user",
                    trials=1,
                    limit=3,
                ),
                out=res_dir / f"{dom}_{cond}.json",
            )

    csv_path = tmp_path / "blind.csv"
    jsonl_path = tmp_path / "blind.jsonl"
    summary = export_blind_sample([res_dir], out_csv=csv_path, out_jsonl=jsonl_path, n=8, seed=42)
    assert summary["exported"] == 8
    assert csv_path.exists()
    assert jsonl_path.exists()
    # Ensure model identity is hidden from blind exports
    jsonl_text = jsonl_path.read_text(encoding="utf-8")
    assert "mock/perfect" not in jsonl_text

    # Populate simulated human annotations for 2 annotators per row
    rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8")))
    annotated_rows = []
    for idx, row in enumerate(rows):
        for ann in ("annA", "annB"):
            r_copy = dict(row)
            r_copy["human_task_success"] = row["rule_reward"]
            r_copy["human_cmi_tier"] = "low" if idx % 2 == 0 else "high"
            r_copy["human_script_ok"] = row["rule_script_ok"]
            r_copy["human_address_form"] = row["rule_address_form"]
            r_copy["human_first_error_source"] = "none" if row["rule_reward"] == "1" else "agent"
            r_copy["annotator_id"] = ann
            annotated_rows.append(r_copy)

    ann_csv = tmp_path / "annotated.csv"
    with ann_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(annotated_rows)

    out_json = tmp_path / "cal.json"
    out_md = tmp_path / "cal.md"
    assert (
        cli_main(
            [
                "annotate",
                "evaluate",
                str(ann_csv),
                "--out",
                str(out_json),
                "--md",
                str(out_md),
            ]
        )
        == 0
    )
    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["n_annotated_rows"] == 16
    assert report["n_multi_annotated_items"] == 8
    assert report["inter_annotator_krippendorff_alpha"] == 1.0
    assert report["task_success_vs_rule"]["cohens_kappa"] == 1.0
    assert out_md.exists()

    # Direct function smoke check
    rep2 = evaluate_annotations(ann_csv, out_json=tmp_path / "cal2.json")
    assert rep2["task_success_vs_judge"]["cohens_kappa"] == 1.0


def test_audit_leakage_detects_synthetic_leakage(tmp_path: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.audit_leakage import audit_leakage

    ev_dir = tmp_path / "eval"
    tr_dir = tmp_path / "train" / "tasks"
    ev_dir.mkdir(parents=True)
    tr_dir.mkdir(parents=True)

    (ev_dir / "tasks.jsonl").write_text(
        json.dumps(
            {
                "id": "bank-0001",
                "user": {"instructions": "Transfer 500 taka to my savings account immediately."},
                "expected_actions": [{"tool": "transfer", "args": {"amount": 500}}],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (tr_dir / "bank.jsonl").write_text(
        json.dumps(
            {
                "id": "bank-9999",
                "user": {"instructions": "Transfer 500 taka to my savings account immediately."},
                "expected_actions": [{"tool": "transfer", "args": {"amount": 500}}],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    rep = audit_leakage(
        train_root=tmp_path / "train",
        eval_roots=(ev_dir,),
        report_out=tmp_path / "decontam.md",
    )
    assert rep["ok"] is False
    assert rep["exact_prompt_matches"] == 1
    assert rep["parameterized_action_signature_matches"] == 1
    assert (tmp_path / "decontam.md").exists()
