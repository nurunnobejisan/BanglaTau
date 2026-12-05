"""Deterministic offline re-scoring of saved trajectory JSONL records.

No model, network or database service is contacted: the scorer is replayed from
the raw transcript, tool calls and final DB captured by the runner, against the
pinned taskset's ground truth. A byte-identical re-score proves a result file
was produced by the recorded inputs and the pinned scorer.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

from banglatau.domains import load_domain
from banglatau.scoring import SCORING_VERSION, Episode, ToolCall, score_episode

__all__ = ["rescore_file", "rescore_paths"]

_COMPARE_FIELDS = (
    "reward",
    "db_match",
    "outputs_ok",
    "forbidden_called",
    "missing_outputs",
    "failure_labels",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rescore_file(path: Path) -> dict[str, Any]:
    """Re-score every record in one trajectory JSONL and report mismatches."""
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = path.read_text(encoding="utf-8")
    records = [json.loads(line) for line in text.splitlines() if line.strip()]
    domains: dict[str, Any] = {}
    tasks: dict[tuple[str, str], Any] = {}
    mismatches: list[dict[str, Any]] = []
    buckets: dict[str, int] = {}

    for index, record in enumerate(records):
        domain_name = str(record["domain"])
        task_id = str(record["task_id"])
        key = (domain_name, task_id)
        if key not in tasks:
            domains.setdefault(domain_name, load_domain(domain_name))
            tasks[key] = next(
                (t for t in domains[domain_name].tasks if t.id == task_id), None
            )
        task = tasks[key]
        label = f"{record.get('condition', '?')}/{task_id}/trial-{record.get('trial', '?')}"
        if task is None:
            mismatches.append({"index": index, "record": label, "reason": "task_not_found"})
            continue

        flags = record.get("episode_flags") or {}
        episode = Episode(
            task=task,
            transcript=record["transcript"],
            tool_calls=[ToolCall(**c) for c in record.get("tool_calls", [])],
            final_db=record["final_db"],
            expected_script=(record.get("profile") or {}).get("script"),
            hit_step_limit=bool(flags.get("hit_step_limit", False)),
            budget_aborted=bool(flags.get("budget_aborted", False)),
            simulator_noncompliant=bool(flags.get("simulator_noncompliant", False)),
            infra_error=bool(flags.get("infra_error", False)),
            infra_error_reason=record.get("infra_error_reason"),
        )
        score = score_episode(task, episode)
        saved = record.get("score") or {}
        diffs = {
            field: {"saved": saved.get(field), "rescored": getattr(score, field)}
            for field in _COMPARE_FIELDS
            if saved.get(field) != getattr(score, field)
        }
        saved_bucket = record.get("outcome_bucket")
        rescored_bucket = str(score.detail.get("outcome_bucket") or "")
        if saved_bucket != rescored_bucket:
            diffs["outcome_bucket"] = {"saved": saved_bucket, "rescored": rescored_bucket}
        if diffs:
            mismatches.append({"index": index, "record": label, "diffs": diffs})
        buckets[rescored_bucket] = buckets.get(rescored_bucket, 0) + 1

    return {
        "path": str(path),
        "sha256": _sha256(path),
        "scoring_version": SCORING_VERSION,
        "schema": "banglatau.rescore/v1",
        "n_records": len(records),
        "n_matched": len(records) - len(mismatches),
        "n_mismatched": len(mismatches),
        "outcome_buckets": dict(sorted(buckets.items())),
        "deterministic": not mismatches,
        "mismatches": mismatches[:100],
    }


def rescore_paths(paths: list[Path]) -> dict[str, Any]:
    reports = [rescore_file(path) for path in paths]
    return {
        "schema": "banglatau.rescore/v1",
        "n_files": len(reports),
        "n_records": sum(r["n_records"] for r in reports),
        "n_matched": sum(r["n_matched"] for r in reports),
        "n_mismatched": sum(r["n_mismatched"] for r in reports),
        "deterministic": all(r["deterministic"] for r in reports),
        "files": reports,
    }
