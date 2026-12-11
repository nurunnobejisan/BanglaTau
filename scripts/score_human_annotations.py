"""Score inter-annotator agreement from human rating sheets.

Inputs are CSV files produced by ``scripts/build_human_sample.py`` with the
rating columns filled in. The script reports coverage, pairwise agreement,
Cohen's kappa for binary labels, Krippendorff's nominal alpha, and ICC(2,1)
for ordinal scales. It never fabricates missing ratings.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence
from itertools import combinations
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.annotate import cohens_kappa, krippendorffs_alpha_nominal  # noqa: E402

BINARY = "task_valid_0_1"
CATEGORICAL = ("first_error_source",)
ORDINAL = ("naturalness_1_5", "register_fidelity_1_5", "confidence_1_5")
DIMENSIONS = (BINARY, *CATEGORICAL, *ORDINAL)
FIRST_ERROR_VALUES = {"none", "agent", "simulator", "infra"}


def _load_sheet(path: Path) -> tuple[str, dict[str, dict[str, Any]]]:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"{path} has no rows")
    annotator = ""
    ratings: dict[str, dict[str, Any]] = {}
    for row in rows:
        task_id = (row.get("task_id") or "").strip()
        if not task_id:
            continue
        annotator = (row.get("annotator_id") or annotator or path.stem).strip()
        ratings[task_id] = {
            dim: _parse_value(row.get(dim, ""), dim, path=path, task_id=task_id)
            for dim in DIMENSIONS
        }
    return annotator, ratings


def _parse_value(raw: str, dim: str, *, path: Path | None = None, task_id: str = "") -> Any:
    text = (raw or "").strip()
    if not text:
        return None
    where = f"{path} task {task_id} column {dim}" if path is not None else f"column {dim}"
    if dim == BINARY:
        try:
            value = int(float(text))
        except ValueError:
            raise ValueError(f"{where}: invalid binary value {text!r}") from None
        if value not in (0, 1):
            raise ValueError(f"{where}: binary value must be 0 or 1, got {text!r}")
        return value
    if dim in ORDINAL:
        try:
            value = int(float(text))
        except ValueError:
            raise ValueError(f"{where}: invalid ordinal value {text!r}") from None
        if not 1 <= value <= 5:
            raise ValueError(f"{where}: ordinal value must be 1..5, got {text!r}")
        return value
    if dim in CATEGORICAL and text not in FIRST_ERROR_VALUES:
        raise ValueError(
            f"{where}: value must be one of {sorted(FIRST_ERROR_VALUES)}, got {text!r}"
        )
    return text


def _pairs(
    sheets: dict[str, dict[str, dict[str, Any]]],
    dim: str,
) -> list[tuple[Any, Any]]:
    names = sorted(sheets)
    pairs: list[tuple[Any, Any]] = []
    for left, right in combinations(names, 2):
        common = sorted(set(sheets[left]) & set(sheets[right]))
        for task_id in common:
            a = sheets[left][task_id].get(dim)
            b = sheets[right][task_id].get(dim)
            if a is not None and b is not None:
                pairs.append((a, b))
    return pairs


def _percent_agreement(pairs: Iterable[tuple[Any, Any]]) -> float | None:
    values = list(pairs)
    if not values:
        return None
    return round(sum(1 for a, b in values if a == b) / len(values), 4)


def _mean_absolute_difference(pairs: Iterable[tuple[Any, Any]]) -> float | None:
    values = list(pairs)
    if not values:
        return None
    return round(sum(abs(float(a) - float(b)) for a, b in values) / len(values), 4)


def _icc_2_1(matrix: Sequence[Sequence[float]]) -> float | None:
    """Two-way random-effects ICC(2,1) for a complete subjects × raters matrix."""
    if not matrix:
        return None
    n = len(matrix)
    k = len(matrix[0])
    if n < 2 or k < 2 or any(len(row) != k for row in matrix):
        return None
    grand = sum(sum(row) for row in matrix) / (n * k)
    row_means = [sum(row) / k for row in matrix]
    col_means = [sum(matrix[i][j] for i in range(n)) / n for j in range(k)]
    ss_rows = k * sum((m - grand) ** 2 for m in row_means)
    ss_cols = n * sum((m - grand) ** 2 for m in col_means)
    ss_error = sum(
        (matrix[i][j] - row_means[i] - col_means[j] + grand) ** 2
        for i in range(n)
        for j in range(k)
    )
    ms_rows = ss_rows / (n - 1)
    ms_cols = ss_cols / (k - 1)
    ms_error = ss_error / ((n - 1) * (k - 1))
    denominator = ms_rows + (k - 1) * ms_error + k * (ms_cols - ms_error) / n
    if abs(denominator) < 1e-12:
        return None
    value = (ms_rows - ms_error) / denominator
    if math.isnan(value) or math.isinf(value):
        return None
    return round(value, 4)


def _complete_matrix(
    sheets: dict[str, dict[str, dict[str, Any]]],
    dim: str,
) -> list[list[float]]:
    names = sorted(sheets)
    if not names:
        return []
    common = set(sheets[names[0]])
    for name in names[1:]:
        common &= set(sheets[name])
    matrix: list[list[float]] = []
    for task_id in common:
        row = [sheets[name][task_id].get(dim) for name in names]
        if all(value is not None for value in row):
            matrix.append([float(value) for value in row])
    return matrix


def score(paths: Sequence[Path]) -> dict[str, Any]:
    sheets: dict[str, dict[str, dict[str, Any]]] = {}
    for path in paths:
        annotator, ratings = _load_sheet(path)
        key = annotator
        suffix = 2
        while key in sheets:
            key = f"{annotator}_{suffix}"
            suffix += 1
        sheets[key] = ratings

    if not sheets:
        raise SystemExit("no annotation sheets loaded")

    all_tasks = sorted(set().union(*(set(r) for r in sheets.values())))

    def _has_any_rating(ratings: dict[str, Any]) -> bool:
        return any(value is not None for value in ratings.values())

    coverage = {
        task_id: sum(
            1
            for ratings in sheets.values()
            if task_id in ratings and _has_any_rating(ratings[task_id])
        )
        for task_id in all_tasks
    }
    any_ratings = any(coverage.values())
    dimensions: dict[str, Any] = {}
    for dim in DIMENSIONS:
        pairs = _pairs(sheets, dim)
        dim_report: dict[str, Any] = {
            "pairs": len(pairs),
            "percent_agreement": _percent_agreement(pairs),
        }
        if dim in {BINARY, *CATEGORICAL}:
            dim_report["cohens_kappa"] = (
                cohens_kappa([str(a) for a, _ in pairs], [str(b) for _, b in pairs])
                if pairs
                else None
            )
            by_task: dict[str, list[str]] = defaultdict(list)
            for name in sorted(sheets):
                for task_id, ratings in sheets[name].items():
                    value = ratings.get(dim)
                    if value is not None:
                        by_task[task_id].append(str(value))
            # Alpha is only defined with at least one item rated by >=2 people.
            multi_rater_items = [vals for vals in by_task.values() if len(vals) >= 2]
            dim_report["krippendorffs_alpha"] = (
                krippendorffs_alpha_nominal(multi_rater_items) if multi_rater_items else None
            )
        if dim in ORDINAL:
            dim_report["mean_absolute_difference"] = _mean_absolute_difference(pairs)
            dim_report["icc_2_1"] = _icc_2_1(_complete_matrix(sheets, dim))

        pair_details = []
        for left, right in combinations(sorted(sheets), 2):
            common = sorted(set(sheets[left]) & set(sheets[right]))
            pair_pairs = [
                (sheets[left][task][dim], sheets[right][task][dim])
                for task in common
                if sheets[left][task].get(dim) is not None
                and sheets[right][task].get(dim) is not None
            ]
            pair_details.append(
                {
                    "left": left,
                    "right": right,
                    "n": len(pair_pairs),
                    "percent_agreement": _percent_agreement(pair_pairs),
                    "mean_absolute_difference": (
                        _mean_absolute_difference(pair_pairs) if dim in ORDINAL else None
                    ),
                }
            )
        dim_report["pairwise"] = pair_details
        dimensions[dim] = dim_report

    return {
        "schema_version": 1,
        "status": "scored" if any_ratings else "empty",
        "annotators": sorted(sheets),
        "tasks": len(all_tasks),
        "coverage": {
            "min": min(coverage.values()) if coverage else 0,
            "max": max(coverage.values()) if coverage else 0,
            "tasks_with_two_or_more": sum(1 for value in coverage.values() if value >= 2),
        },
        "dimensions": dimensions,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheets", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, help="write JSON report here")
    args = parser.parse_args(argv)
    report = score(args.sheets)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
