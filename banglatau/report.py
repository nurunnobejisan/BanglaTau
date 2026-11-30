"""Failure-breakdown report: Markdown tables generated from saved result JSONs.

Unlike ``leaderboard.py`` (which promotes provenance-valid rows to the public
table), the report is an *analysis* artefact: it summarises every valid cell,
breaks failures down by taxonomy label, lists failing tasks, and records
rejected/quarantined files with reasons — everything a paper appendix needs,
reproducible straight from ``results/``.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from banglatau.leaderboard import collect_results
from banglatau.paths import results_dir

__all__ = ["build_report", "render_report", "write_report"]

_HEADER = "# BanglaTau Failure-Breakdown Report\n"
_PREAMBLE = (
    "\nGenerated from `results/*.json` by `banglatau report`. "
    "Only provenance-valid, non-dry-run cells appear in the summary; "
    "rejected files are listed with their reason.\n"
)


def _cell_rows(directory: Path) -> list[dict[str, Any]]:
    """Per-cell summary rows in deterministic (domain, condition) order."""
    rows: list[dict[str, Any]] = []
    entries = collect_results(directory, validate_provenance=True)
    for entry in entries:
        result_file = directory / str(entry.extra.get("result_file", ""))
        data = json.loads(result_file.read_text(encoding="utf-8")) if result_file.exists() else {}
        agg = data.get("aggregate") or {}
        rows.append(
            {
                "file": entry.extra.get("result_file", ""),
                "model": entry.model,
                "user_model": entry.user_model,
                "domain": entry.domain,
                "condition": entry.condition,
                "n_tasks": entry.n_tasks,
                "trials": entry.trials,
                "pass1": entry.pass1,
                "pass_hat": entry.pass_hat,
                "mean_reward": entry.mean_reward,
                "mean_episode_s": agg.get("mean_episode_s"),
                "compliance": data.get("simulator_compliance"),
                "cost_usd": entry.cost_usd,
                "failures": entry.failures,
                "tasks": data.get("tasks") or {},
            }
        )
    rows.sort(key=lambda r: (r["domain"], r["condition"], r["model"]))
    return rows


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)


def _summary_table(rows: list[dict[str, Any]]) -> str:
    lines = [
        "## Cell summary\n",
        "| file | domain | condition | model | n_tasks | trials | pass^1 | mean_reward | mean_episode_s | compliance | cost_usd |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| `{r['file']}` | {r['domain']} | {r['condition']} | {r['model']} | {r['n_tasks']} | "
            f"{r['trials']} | {_fmt(r['pass1'])} | {_fmt(r['mean_reward'])} | "
            f"{_fmt(r['mean_episode_s'])} | {_fmt(r['compliance'])} | {_fmt(r['cost_usd'])} |"
        )
    return "\n".join(lines) + "\n"


def _trial_failures(rows: list[dict[str, Any]]) -> tuple[Counter[str], list[tuple[str, str, str, list[str]]]]:
    """Count failure labels from per-task trials (the source of truth)."""
    total: Counter[str] = Counter()
    failing_tasks: list[tuple[str, str, str, list[str]]] = []
    for r in rows:
        for task_id, trials in sorted(r["tasks"].items()):
            for trial in trials:
                if trial.get("reward") == 1:
                    continue
                labels = sorted(trial.get("failure_labels") or [])
                total.update(labels)
                failing_tasks.append((r["domain"], r["condition"], str(task_id), labels))
    return total, failing_tasks


def _failure_totals(rows: list[dict[str, Any]]) -> Counter[str]:
    """Failure-label counts, preferring per-task trials over the aggregate."""
    total, _ = _trial_failures(rows)
    if total:
        return total
    return Counter({k: v for r in rows for k, v in r["failures"].items()})


def _taxonomy_tables(rows: list[dict[str, Any]]) -> str:
    per_cell: list[tuple[str, str, Counter[str]]] = []
    for r in rows:
        cell_total, _ = _trial_failures([r])
        if not cell_total:
            # fall back to the aggregate recorded in the result JSON
            cell_total = Counter(r["failures"])
        per_cell.append((r["domain"], r["condition"], cell_total))
    total, failing = _trial_failures(rows)

    lines = ["## Failure taxonomy (all cells)\n"]
    if total:
        lines += [
            "| failure label | episodes |",
            "|---|---:|",
        ]
        for label, count in sorted(total.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"| `{label}` | {count} |")
    else:
        lines.append("_No failures recorded in any valid cell._\n")

    lines += ["\n## Failure labels per cell\n", "| domain | condition | labels (episodes) |", "|---|---|---|"]
    for domain, condition, labels in per_cell:
        rendered = ", ".join(f"`{k}`×{v}" for k, v in sorted(labels.items())) or "—"
        lines.append(f"| {domain} | {condition} | {rendered} |")

    lines += ["\n## Failing episodes\n", "| domain | condition | task | labels |", "|---|---|---|---|"]
    if failing:
        for domain, condition, task_id, episode_labels in failing:
            rendered = ", ".join(f"`{x}`" for x in episode_labels) or "—"
            lines.append(f"| {domain} | {condition} | {task_id} | {rendered} |")
    else:
        lines.append("_None._")
    return "\n".join(lines) + "\n"


def _rejected_table(rejected: list[dict[str, str]]) -> str:
    lines = ["\n## Rejected / quarantined files\n"]
    if rejected:
        lines += ["| file | reason |", "|---|---|"]
        for item in rejected:
            lines.append(f"| `{item['file']}` | {item['reason']} |")
    else:
        lines.append("_None._")
    return "\n".join(lines) + "\n"


def render_report(directory: Path | None = None) -> str:
    """Render the full Markdown report for ``directory`` (default: results/)."""
    base = directory or results_dir()
    rejected: list[dict[str, str]] = []
    collect_results(base, rejected=rejected, validate_provenance=True)
    rows = _cell_rows(base)
    parts = [_HEADER, _PREAMBLE, _summary_table(rows), _taxonomy_tables(rows)]
    if rejected:
        parts.append(_rejected_table(rejected))
    return "\n".join(parts)


def build_report(directory: Path | None = None) -> dict[str, Any]:
    """Machine-readable counterpart of :func:`render_report`."""
    base = directory or results_dir()
    rejected: list[dict[str, str]] = []
    collect_results(base, rejected=rejected, validate_provenance=True)
    rows = _cell_rows(base)
    total = _failure_totals(rows)
    return {
        "cells": [{k: v for k, v in r.items() if k != "tasks"} for r in rows],
        "failure_totals": dict(sorted(total.items(), key=lambda kv: (-kv[1], kv[0]))),
        "rejected": rejected,
    }


def write_report(directory: Path | None = None, out: Path | None = None) -> Path:
    """Write ``REPORT.md`` (default) next to the results and return its path."""
    base = directory or results_dir()
    target = out or (base / "REPORT.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_report(base), encoding="utf-8")
    return target
