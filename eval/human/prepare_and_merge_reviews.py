#!/usr/bin/env python3
"""Prepare per-annotator review CSVs and validate/merge completed Bengali human reviews.

Usage:
  # 1. Export clean per-annotator sheets (UTF-8 BOM for Excel)
  uv run python eval/human/prepare_and_merge_reviews.py --export-annotator-sheets

  # 2. Validate & merge completed sheets
  uv run python eval/human/prepare_and_merge_reviews.py --validate-and-merge \
    --inputs eval/human/sheets/annotator_1.csv eval/human/sheets/annotator_2.csv eval/human/sheets/annotator_3.csv \
    --out-dir eval/human/merged
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any

REQUIRED_COLUMNS = [
    "task_id",
    "domain",
    "difficulty",
    "script",
    "address_form",
    "persona",
    "instructions",
    "known_info",
    "annotator_id",
    "task_valid_0_1",
    "naturalness_1_5",
    "register_fidelity_1_5",
    "first_error_source",
    "confidence_1_5",
    "notes",
]

RATING_COLUMNS = [
    "task_valid_0_1",
    "naturalness_1_5",
    "register_fidelity_1_5",
    "first_error_source",
    "confidence_1_5",
]

VALID_ERROR_SOURCES = {"none", "simulator", "agent", "infra"}


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"Empty CSV or missing header: {path}")
        missing = [c for c in REQUIRED_COLUMNS if c not in reader.fieldnames]
        if missing:
            raise ValueError(f"Missing required columns in {path}: {missing}")
        return [dict(row) for row in reader]


def export_annotator_sheets(
    input_csv: Path,
    out_dir: Path,
    num_annotators: int = 3,
    utf8_bom: bool = True,
) -> list[Path]:
    """Export per-annotator CSVs with locked metadata and blank rating columns."""
    rows = _read_csv(input_csv)
    out_dir.mkdir(parents=True, exist_ok=True)
    encoding = "utf-8-sig" if utf8_bom else "utf-8"
    written: list[Path] = []

    for idx in range(1, num_annotators + 1):
        annotator_id = f"annotator_{idx}"
        out_path = out_dir / f"{annotator_id}.csv"
        with out_path.open("w", encoding=encoding, newline="") as f:
            writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS)
            writer.writeheader()
            for row in rows:
                clean_row = {col: row.get(col, "") for col in REQUIRED_COLUMNS}
                clean_row["annotator_id"] = annotator_id
                for rcol in [*RATING_COLUMNS, "notes"]:
                    clean_row[rcol] = ""
                writer.writerow(clean_row)
        written.append(out_path)
    return written


def validate_annotator_rows(
    rows: list[dict[str, str]],
    source_name: str,
    expected_task_ids: set[str] | None = None,
) -> list[str]:
    """Validate a single annotator's completed CSV rows. Returns list of error strings."""
    errors: list[str] = []
    seen_ids: set[str] = set()

    for line_no, row in enumerate(rows, start=2):
        tid = (row.get("task_id") or "").strip()
        if not tid:
            errors.append(f"{source_name}:{line_no}: missing task_id")
            continue
        if tid in seen_ids:
            errors.append(f"{source_name}:{line_no}: duplicate task_id '{tid}'")
        seen_ids.add(tid)

        tv = (row.get("task_valid_0_1") or "").strip()
        if tv not in {"0", "1"}:
            errors.append(
                f"{source_name}:{line_no} ({tid}): invalid task_valid_0_1 '{tv}' (expected 0 or 1)"
            )

        for col in ("naturalness_1_5", "register_fidelity_1_5", "confidence_1_5"):
            val = (row.get(col) or "").strip()
            if val not in {"1", "2", "3", "4", "5"}:
                errors.append(
                    f"{source_name}:{line_no} ({tid}): invalid {col} '{val}' (expected 1-5)"
                )

        err_src = (row.get("first_error_source") or "").strip().lower()
        if err_src not in VALID_ERROR_SOURCES:
            errors.append(
                f"{source_name}:{line_no} ({tid}): invalid first_error_source '{err_src}' "
                f"(expected one of {sorted(VALID_ERROR_SOURCES)})"
            )

    if expected_task_ids is not None:
        missing_ids = sorted(expected_task_ids - seen_ids)
        if missing_ids:
            errors.append(
                f"{source_name}: missing {len(missing_ids)} task_id(s), e.g. {missing_ids[:5]}"
            )
    return errors


def cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float | None:
    """Compute Cohen's kappa for two aligned label lists."""
    if len(labels_a) != len(labels_b) or not labels_a:
        return None
    n = len(labels_a)
    p_o = sum(a == b for a, b in zip(labels_a, labels_b, strict=True)) / n
    cats = sorted(set(labels_a) | set(labels_b))
    count_a = Counter(labels_a)
    count_b = Counter(labels_b)
    p_e = sum((count_a[c] / n) * (count_b[c] / n) for c in cats)
    if math.isclose(1.0 - p_e, 0.0):
        return 1.0 if math.isclose(p_o, 1.0) else 0.0
    return (p_o - p_e) / (1.0 - p_e)


def fleiss_kappa(matrix: list[list[str]]) -> float | None:
    """Compute Fleiss' kappa. matrix[i] is the list of ratings for item i across k raters."""
    if not matrix or not matrix[0]:
        return None
    n_items = len(matrix)
    k_raters = len(matrix[0])
    if k_raters < 2:
        return None

    cats = sorted({label for row in matrix for label in row})
    cat_idx = {c: i for i, c in enumerate(cats)}
    counts = [[0] * len(cats) for _ in range(n_items)]
    for i, row in enumerate(matrix):
        if len(row) != k_raters:
            raise ValueError("All items must have the same number of raters for Fleiss' kappa")
        for label in row:
            counts[i][cat_idx[label]] += 1

    p_i_sum = 0.0
    for row_counts in counts:
        p_i_sum += (sum(c * c for c in row_counts) - k_raters) / (k_raters * (k_raters - 1))
    p_bar = p_i_sum / n_items

    total_ratings = n_items * k_raters
    p_j = [sum(counts[i][j] for i in range(n_items)) / total_ratings for j in range(len(cats))]
    p_e = sum(p * p for p in p_j)
    if math.isclose(1.0 - p_e, 0.0):
        return 1.0 if math.isclose(p_bar, 1.0) else 0.0
    return (p_bar - p_e) / (1.0 - p_e)


def krippendorffs_alpha_nominal(matrix: list[list[str]]) -> float | None:
    """Compute Krippendorff's alpha (nominal metric) for items x raters."""
    if not matrix:
        return None
    cats = sorted({label for row in matrix for label in row if label != ""})
    if len(cats) <= 1:
        return 1.0

    # Observed disagreement D_o
    d_o_num = 0.0
    n_total = 0
    total_counts: Counter[str] = Counter()

    for row in matrix:
        valid = [x for x in row if x != ""]
        m_u = len(valid)
        if m_u < 2:
            continue
        n_total += m_u
        total_counts.update(valid)
        row_counts = Counter(valid)
        disagreements = sum(
            row_counts[c1] * row_counts[c2] for c1 in row_counts for c2 in row_counts if c1 != c2
        )
        d_o_num += disagreements / (m_u - 1)

    if n_total < 2:
        return None
    d_o = d_o_num / n_total

    # Expected disagreement D_e
    d_e_num = sum(
        total_counts[c1] * total_counts[c2]
        for c1 in total_counts
        for c2 in total_counts
        if c1 != c2
    )
    d_e = d_e_num / (n_total * (n_total - 1))
    if math.isclose(d_e, 0.0):
        return 1.0 if math.isclose(d_o, 0.0) else 0.0
    return 1.0 - (d_o / d_e)


def compute_judge_calibration(
    merged_rows: list[dict[str, Any]],
    judge_jsonl: Path,
) -> dict[str, Any]:
    """Compare human majority first_error_source / task_valid against judge predictions."""
    judge_by_id: dict[str, str] = {}
    with judge_jsonl.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            obj = json.loads(line)
            tid = str(obj.get("task_id", "")).strip()
            pred = str(obj.get("first_error_source", "")).strip().lower()
            if tid and pred:
                judge_by_id[tid] = pred

    y_true: list[str] = []
    y_pred: list[str] = []
    for row in merged_rows:
        tid = row["task_id"]
        if tid in judge_by_id and row.get("first_error_source_majority"):
            y_true.append(row["first_error_source_majority"])
            y_pred.append(judge_by_id[tid])

    if not y_true:
        return {"matched_tasks": 0, "accuracy": None, "macro_f1": None}

    accuracy = sum(t == p for t, p in zip(y_true, y_pred, strict=True)) / len(y_true)
    labels = sorted(set(y_true) | set(y_pred))
    f1s: list[float] = []
    for lbl in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == lbl and p == lbl)
        fp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t != lbl and p == lbl)
        fn = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == lbl and p != lbl)
        denom = 2 * tp + fp + fn
        f1s.append((2 * tp / denom) if denom > 0 else 0.0)
    return {
        "matched_tasks": len(y_true),
        "accuracy": round(accuracy, 4),
        "macro_f1": round(sum(f1s) / len(f1s), 4),
    }


def validate_and_merge(
    input_csvs: list[Path],
    out_dir: Path,
    canonical_csv: Path | None = None,
    judge_jsonl: Path | None = None,
) -> dict[str, Any]:
    """Validate completed annotator CSVs, compute agreement, flag disagreements, and merge."""
    if len(input_csvs) < 2:
        raise ValueError("Need at least 2 annotator CSVs to compute agreement and merge.")

    expected_ids: set[str] | None = None
    if canonical_csv is not None and canonical_csv.exists():
        expected_ids = {r["task_id"].strip() for r in _read_csv(canonical_csv) if r.get("task_id")}

    all_errors: list[str] = []
    by_annotator: dict[str, dict[str, dict[str, str]]] = {}
    annotator_names: list[str] = []

    for idx, path in enumerate(input_csvs, start=1):
        rows = _read_csv(path)
        errs = validate_annotator_rows(rows, path.name, expected_task_ids=expected_ids)
        all_errors.extend(errs)
        ann_name = (rows[0].get("annotator_id") or "").strip() or f"annotator_{idx}"
        if ann_name in by_annotator:
            ann_name = f"{ann_name}_{idx}"
        annotator_names.append(ann_name)
        by_annotator[ann_name] = {r["task_id"].strip(): r for r in rows if r.get("task_id")}

    if all_errors:
        raise ValueError("Validation failed:\n" + "\n".join(all_errors))

    task_ids = sorted(set.intersection(*(set(m.keys()) for m in by_annotator.values())))
    if not task_ids:
        raise ValueError("No overlapping task_ids found across annotator CSVs.")

    out_dir.mkdir(parents=True, exist_ok=True)
    merged_rows: list[dict[str, Any]] = []
    disagreements: list[dict[str, Any]] = []

    for tid in task_ids:
        first_row = by_annotator[annotator_names[0]][tid]
        tv_vals = [by_annotator[a][tid]["task_valid_0_1"].strip() for a in annotator_names]
        nat_vals = [int(by_annotator[a][tid]["naturalness_1_5"].strip()) for a in annotator_names]
        reg_vals = [
            int(by_annotator[a][tid]["register_fidelity_1_5"].strip()) for a in annotator_names
        ]
        err_vals = [
            by_annotator[a][tid]["first_error_source"].strip().lower() for a in annotator_names
        ]
        conf_vals = [int(by_annotator[a][tid]["confidence_1_5"].strip()) for a in annotator_names]

        tv_maj = Counter(tv_vals).most_common(1)[0][0]
        err_maj = Counter(err_vals).most_common(1)[0][0]
        has_disagreement = len(set(tv_vals)) > 1 or len(set(err_vals)) > 1

        merged_item = {
            "task_id": tid,
            "domain": first_row["domain"],
            "difficulty": first_row["difficulty"],
            "script": first_row["script"],
            "address_form": first_row["address_form"],
            "task_valid_majority": int(tv_maj),
            "naturalness_mean": round(sum(nat_vals) / len(nat_vals), 3),
            "register_fidelity_mean": round(sum(reg_vals) / len(reg_vals), 3),
            "first_error_source_majority": err_maj,
            "confidence_mean": round(sum(conf_vals) / len(conf_vals), 3),
            "needs_adjudication": has_disagreement,
        }
        merged_rows.append(merged_item)

        if has_disagreement:
            disagreements.append(
                {
                    "task_id": tid,
                    "task_valid_votes": "|".join(tv_vals),
                    "first_error_source_votes": "|".join(err_vals),
                    "annotators": "|".join(annotator_names),
                }
            )

    # Agreement metrics
    agreement: dict[str, Any] = {
        "num_tasks": len(task_ids),
        "num_annotators": len(annotator_names),
        "annotators": annotator_names,
        "disagreement_count": len(disagreements),
        "fields": {},
    }

    for field in ("task_valid_0_1", "first_error_source"):
        matrix = [
            [by_annotator[a][tid][field].strip().lower() for a in annotator_names]
            for tid in task_ids
        ]
        exact_pct = sum(len(set(row)) == 1 for row in matrix) / len(matrix)
        pairwise_cohen: dict[str, float | None] = {}
        for i, j in combinations(range(len(annotator_names)), 2):
            pair_key = f"{annotator_names[i]}_vs_{annotator_names[j]}"
            col_i = [row[i] for row in matrix]
            col_j = [row[j] for row in matrix]
            k_val = cohens_kappa(col_i, col_j)
            pairwise_cohen[pair_key] = round(k_val, 4) if k_val is not None else None

        fk = fleiss_kappa(matrix)
        ka = krippendorffs_alpha_nominal(matrix)
        agreement["fields"][field] = {
            "exact_agreement_pct": round(exact_pct * 100.0, 2),
            "cohens_kappa_pairwise": pairwise_cohen,
            "fleiss_kappa": round(fk, 4) if fk is not None else None,
            "krippendorffs_alpha": round(ka, 4) if ka is not None else None,
        }

    if judge_jsonl is not None and judge_jsonl.exists():
        agreement["judge_calibration"] = compute_judge_calibration(merged_rows, judge_jsonl)

    # Write outputs
    merged_csv_path = out_dir / "merged_labels.csv"
    with merged_csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(merged_rows[0].keys()))
        writer.writeheader()
        writer.writerows(merged_rows)

    disagreements_path = out_dir / "disagreements.csv"
    with disagreements_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["task_id", "task_valid_votes", "first_error_source_votes", "annotators"],
        )
        writer.writeheader()
        writer.writerows(disagreements)

    report_path = out_dir / "agreement_report.json"
    report_path.write_text(
        json.dumps(agreement, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    return agreement


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare and merge BanglaTau human review sheets.")
    parser.add_argument("--export-annotator-sheets", action="store_true")
    parser.add_argument("--validate-and-merge", action="store_true")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("eval/human/task_review_sheet.csv"),
        help="Canonical blank review sheet CSV",
    )
    parser.add_argument("--inputs", nargs="+", type=Path, help="Completed annotator CSVs")
    parser.add_argument("--out-dir", type=Path, default=Path("eval/human/sheets"))
    parser.add_argument("--num-annotators", type=int, default=3)
    parser.add_argument("--no-utf8-bom", action="store_true")
    parser.add_argument("--judge-predictions", type=Path, default=None)
    args = parser.parse_args()

    if args.export_annotator_sheets:
        paths = export_annotator_sheets(
            input_csv=args.input,
            out_dir=args.out_dir,
            num_annotators=args.num_annotators,
            utf8_bom=not args.no_utf8_bom,
        )
        for p in paths:
            print(f"Exported: {p}")
    elif args.validate_and_merge:
        if not args.inputs:
            parser.error("--inputs is required with --validate-and-merge")
        report = validate_and_merge(
            input_csvs=args.inputs,
            out_dir=args.out_dir,
            canonical_csv=args.input if args.input.exists() else None,
            judge_jsonl=args.judge_predictions,
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        parser.error("Specify either --export-annotator-sheets or --validate-and-merge")


if __name__ == "__main__":
    main()
