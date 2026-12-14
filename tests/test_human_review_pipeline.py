from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from eval.human.prepare_and_merge_reviews import (
    REQUIRED_COLUMNS,
    cohens_kappa,
    export_annotator_sheets,
    fleiss_kappa,
    krippendorffs_alpha_nominal,
    validate_and_merge,
)


def _write_sheet(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _base_row(task_id: str, annotator_id: str = "") -> dict[str, str]:
    return {
        "task_id": task_id,
        "domain": "mfs",
        "difficulty": "easy",
        "script": "bangla",
        "address_form": "apni",
        "persona": "Test User",
        "instructions": "Check balance",
        "known_info": "{}",
        "annotator_id": annotator_id,
        "task_valid_0_1": "",
        "naturalness_1_5": "",
        "register_fidelity_1_5": "",
        "first_error_source": "",
        "confidence_1_5": "",
        "notes": "",
    }


def test_export_annotator_sheets_utf8_bom(tmp_path: Path) -> None:
    src = tmp_path / "task_review_sheet.csv"
    _write_sheet(src, [_base_row("mfs-0001"), _base_row("mfs-0002")])

    out_dir = tmp_path / "sheets"
    paths = export_annotator_sheets(src, out_dir, num_annotators=3, utf8_bom=True)
    assert len(paths) == 3
    for idx, p in enumerate(paths, start=1):
        assert p.name == f"annotator_{idx}.csv"
        raw = p.read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf")


def test_agreement_metrics_perfect_and_partial() -> None:
    assert cohens_kappa(["1", "0", "1", "0"], ["1", "0", "1", "0"]) == pytest.approx(1.0)
    assert fleiss_kappa([["1", "1", "1"], ["0", "0", "0"]]) == pytest.approx(1.0)
    assert krippendorffs_alpha_nominal([["none", "none"], ["agent", "agent"]]) == pytest.approx(1.0)


def test_validate_and_merge_happy_path_and_disagreement(tmp_path: Path) -> None:
    canonical = tmp_path / "canonical.csv"
    _write_sheet(canonical, [_base_row("mfs-0001"), _base_row("mfs-0002")])

    a1 = tmp_path / "a1.csv"
    a2 = tmp_path / "a2.csv"
    a3 = tmp_path / "a3.csv"

    r1_a1 = {
        **_base_row("mfs-0001", "annotator_1"),
        "task_valid_0_1": "1",
        "naturalness_1_5": "5",
        "register_fidelity_1_5": "5",
        "first_error_source": "none",
        "confidence_1_5": "5",
    }
    r2_a1 = {
        **_base_row("mfs-0002", "annotator_1"),
        "task_valid_0_1": "1",
        "naturalness_1_5": "4",
        "register_fidelity_1_5": "4",
        "first_error_source": "agent",
        "confidence_1_5": "4",
    }

    r1_a2 = {
        **_base_row("mfs-0001", "annotator_2"),
        "task_valid_0_1": "1",
        "naturalness_1_5": "5",
        "register_fidelity_1_5": "5",
        "first_error_source": "none",
        "confidence_1_5": "5",
    }
    r2_a2 = {
        **_base_row("mfs-0002", "annotator_2"),
        "task_valid_0_1": "0",
        "naturalness_1_5": "2",
        "register_fidelity_1_5": "3",
        "first_error_source": "simulator",
        "confidence_1_5": "3",
    }

    r1_a3 = {
        **_base_row("mfs-0001", "annotator_3"),
        "task_valid_0_1": "1",
        "naturalness_1_5": "4",
        "register_fidelity_1_5": "5",
        "first_error_source": "none",
        "confidence_1_5": "5",
    }
    r2_a3 = {
        **_base_row("mfs-0002", "annotator_3"),
        "task_valid_0_1": "1",
        "naturalness_1_5": "4",
        "register_fidelity_1_5": "4",
        "first_error_source": "agent",
        "confidence_1_5": "4",
    }

    _write_sheet(a1, [r1_a1, r2_a1])
    _write_sheet(a2, [r1_a2, r2_a2])
    _write_sheet(a3, [r1_a3, r2_a3])

    judge_file = tmp_path / "judge.jsonl"
    judge_file.write_text(
        json.dumps({"task_id": "mfs-0001", "first_error_source": "none"})
        + "\n"
        + json.dumps({"task_id": "mfs-0002", "first_error_source": "agent"})
        + "\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "merged"
    report = validate_and_merge(
        [a1, a2, a3], out_dir, canonical_csv=canonical, judge_jsonl=judge_file
    )
    assert report["num_tasks"] == 2
    assert report["disagreement_count"] == 1
    assert report["judge_calibration"]["accuracy"] == pytest.approx(1.0)
    assert (out_dir / "merged_labels.csv").exists()
    assert (out_dir / "disagreements.csv").exists()
    assert (out_dir / "agreement_report.json").exists()


def test_validate_and_merge_rejects_invalid_values(tmp_path: Path) -> None:
    a1 = tmp_path / "a1.csv"
    a2 = tmp_path / "a2.csv"
    bad = {
        **_base_row("mfs-0001", "annotator_1"),
        "task_valid_0_1": "9",
        "naturalness_1_5": "5",
        "register_fidelity_1_5": "5",
        "first_error_source": "none",
        "confidence_1_5": "5",
    }
    good = {
        **_base_row("mfs-0001", "annotator_2"),
        "task_valid_0_1": "1",
        "naturalness_1_5": "5",
        "register_fidelity_1_5": "5",
        "first_error_source": "none",
        "confidence_1_5": "5",
    }
    _write_sheet(a1, [bad])
    _write_sheet(a2, [good])

    with pytest.raises(ValueError, match="invalid task_valid_0_1"):
        validate_and_merge([a1, a2], tmp_path / "out")
