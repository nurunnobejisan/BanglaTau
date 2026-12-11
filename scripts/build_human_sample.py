"""Build the 192-task human-validation sheet for the frozen v1.0 core.

This script only exports real task text and blank rating columns. It never
invents labels. Re-running is safe: an existing sheet with any filled rating is
left untouched unless ``--force`` is passed.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.defaults import LAUNCH_CORE_TASKS, LAUNCH_DOMAINS  # noqa: E402
from banglatau.domains import load_domain  # noqa: E402

RATING_COLUMNS = (
    "task_valid_0_1",
    "naturalness_1_5",
    "register_fidelity_1_5",
    "first_error_source",
    "confidence_1_5",
    "notes",
)
CSV_COLUMNS = (
    "task_id",
    "domain",
    "difficulty",
    "script",
    "address_form",
    "persona",
    "instructions",
    "known_info",
    "annotator_id",
    *RATING_COLUMNS,
)


def _task_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for domain_name in LAUNCH_DOMAINS:
        domain = load_domain(domain_name)
        for task in domain.tasks:
            rows.append(
                {
                    "task_id": task.id,
                    "domain": task.domain,
                    "difficulty": task.difficulty,
                    "script": task.user.script,
                    "address_form": task.user.address_form,
                    "persona": task.user.persona,
                    "instructions": task.user.instructions,
                    "known_info": task.user.known_info,
                }
            )
    return rows


def _has_labels(path: Path) -> bool:
    if not path.exists():
        return False
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if any((row.get(col) or "").strip() for col in RATING_COLUMNS):
                return True
    return False


def build(
    out_dir: Path = ROOT / "eval" / "human",
    *,
    force: bool = False,
) -> dict[str, Any]:
    rows = _task_rows()
    if len(rows) != LAUNCH_CORE_TASKS:
        raise SystemExit(
            f"expected {LAUNCH_CORE_TASKS} core tasks, found {len(rows)}; "
            "refusing to build an inconsistent human sample"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / "task_sample_v1.0.jsonl"
    csv_path = out_dir / "task_review_sheet.csv"

    if _has_labels(csv_path) and not force:
        raise SystemExit(
            f"{csv_path} already contains ratings; refusing to overwrite. "
            "Use --force only after archiving the labeled sheet."
        )

    with jsonl_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            record = {key: row.get(key, "") for key in CSV_COLUMNS}
            record["known_info"] = json.dumps(
                row.get("known_info") or {}, ensure_ascii=False, sort_keys=True
            )
            for col in RATING_COLUMNS:
                record[col] = ""
            writer.writerow(record)

    counts: dict[str, int] = {}
    for row in rows:
        counts[row["domain"]] = counts.get(row["domain"], 0) + 1
    return {
        "tasks": len(rows),
        "per_domain": counts,
        "jsonl": str(jsonl_path),
        "csv": str(csv_path),
        "labels_present": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "eval" / "human")
    parser.add_argument("--force", action="store_true", help="overwrite a labeled sheet")
    args = parser.parse_args(argv)
    result = build(args.out_dir, force=args.force)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
