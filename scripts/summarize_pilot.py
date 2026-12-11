"""Summarize pilot run result JSON files into a Markdown table.

Pilot run outputs are local (gitignored) but remain the record of a pilot.
This script reads the per-cell result files and prints a compact table plus
totals. It is a reporting aid, not a model evaluation.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.scoring import is_quarantined_trial  # noqa: E402


def _cell_name(document: dict[str, Any]) -> str:
    domain = document.get("domain", "?")
    condition = document.get("condition_id") or document.get("condition", "?")
    return f"{domain}_{condition}"


def _count(value: Any) -> int:
    if isinstance(value, list):
        return len(value)
    return int(value or 0)


def _clean_counts(document: dict[str, Any]) -> tuple[int, int, int]:
    """Return (passed episodes, clean episodes, clean tasks) from task rewards.

    Quarantined trials are excluded exactly as in metrics.aggregate, so the
    totals never reconstruct counts from pass^1 and n_tasks.
    """
    passed = clean_episodes = clean_tasks = 0
    tasks = document.get("tasks") or {}
    if not isinstance(tasks, dict):
        return passed, clean_episodes, clean_tasks
    for trials in tasks.values():
        if not isinstance(trials, list):
            continue
        rewards = [
            int(trial.get("reward", 0))
            for trial in trials
            if isinstance(trial, dict)
            and not is_quarantined_trial(trial.get("failure_labels") or [])
        ]
        if rewards:
            clean_tasks += 1
            clean_episodes += len(rewards)
            passed += sum(rewards)
    return passed, clean_episodes, clean_tasks


def summarize(paths: list[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(paths):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(document, dict):
            continue
        aggregate = document.get("aggregate") or {}
        pass_hat = aggregate.get("pass_hat") or {}
        passed, clean_episodes, clean_tasks = _clean_counts(document)
        rows.append(
            {
                "cell": _cell_name(document),
                "tasks": aggregate.get("n_tasks", 0),
                "pass^1": pass_hat.get("pass^1"),
                "repairs": _count(aggregate.get("simulator_fact_repairs", 0)),
                "fact_error_turns": _count(aggregate.get("simulator_fact_error_turns", 0)),
                "passed_episodes": passed,
                "clean_episodes": clean_episodes,
                "clean_tasks": clean_tasks,
                "wall_clock_s": document.get("wall_clock_s"),
            }
        )
    rows.sort(key=lambda row: row["cell"])
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="result JSON files or directories (default: eval/pilot/runs)",
    )
    args = parser.parse_args(argv)

    default_dir = ROOT / "eval" / "pilot" / "runs"
    paths = args.paths or [default_dir]
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(path.rglob("*.json")))
        elif path.is_file():
            files.append(path)

    rows = summarize(files)
    if not rows:
        print("no result files found")
        return 0

    print("| Cell | Tasks | pass^1 | Repairs | Fact-error turns |")
    print("|---|---|---|---|---|")
    for row in rows:
        pass_value = row["pass^1"]
        print(
            f"| {row['cell']} | {row['tasks']} | "
            f"{pass_value if pass_value is not None else 'n/a'} | "
            f"{row['repairs']} | {row['fact_error_turns']} |"
        )
    total_repairs = sum(int(row["repairs"]) for row in rows)
    total_fact_errors = sum(int(row["fact_error_turns"]) for row in rows)
    passed_episodes = sum(int(row["passed_episodes"]) for row in rows)
    clean_episodes = sum(int(row["clean_episodes"]) for row in rows)
    clean_tasks = sum(int(row["clean_tasks"]) for row in rows)
    print()
    print(
        f"total: {clean_tasks} clean tasks ({clean_episodes} clean episodes), "
        f"passed episodes = {passed_episodes}/{clean_episodes}, "
        f"repairs = {total_repairs}, fact-error turns = {total_fact_errors}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
