"""Structured trajectory & telemetry JSONL exporter for BanglaTau backend."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def export_run_to_jsonl(result_json: Path, out_jsonl: Path) -> int:
    """Flatten a BanglaTau result JSON into per-trial JSONL telemetry records."""
    data: dict[str, Any] = json.loads(result_json.read_text(encoding="utf-8"))
    domain = str(data.get("domain", ""))
    condition = str(data.get("condition", ""))
    agent_model = str(data.get("agent_model", ""))
    tasks: dict[str, list[dict[str, Any]]] = data.get("tasks", {})

    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with out_jsonl.open("w", encoding="utf-8") as f:
        for task_id, trials in tasks.items():
            for trial_idx, trial in enumerate(trials):
                detail = trial.get("detail", {})
                record = {
                    "task_id": task_id,
                    "trial_idx": trial_idx,
                    "domain": domain,
                    "condition": condition,
                    "agent_model": agent_model,
                    "reward": trial.get("reward", 0),
                    "db_match": bool(trial.get("db_match", False)),
                    "outputs_ok": bool(trial.get("outputs_ok", False)),
                    "n_turns": int(detail.get("n_turns", 0)),
                    "tool_calls_count": len(detail.get("tool_calls", [])),
                    "failure_labels": trial.get("failure_labels", []),
                }
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1
    return count
