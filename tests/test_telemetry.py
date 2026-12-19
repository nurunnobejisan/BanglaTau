from __future__ import annotations

import json
from pathlib import Path

from banglatau.telemetry import export_run_to_jsonl


def test_export_run_to_jsonl(tmp_path: Path) -> None:
    src = tmp_path / "run.json"
    src.write_text(
        json.dumps(
            {
                "domain": "mfs",
                "condition": "C2",
                "agent_model": "ollama/qwen3.5:9b",
                "tasks": {
                    "mfs-0001": [
                        {
                            "reward": 1,
                            "db_match": True,
                            "outputs_ok": True,
                            "failure_labels": [],
                            "detail": {"n_turns": 4, "tool_calls": [{"name": "get_balance"}]},
                        }
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "telemetry.jsonl"
    n = export_run_to_jsonl(src, out)
    assert n == 1
    row = json.loads(out.read_text(encoding="utf-8").strip())
    assert row["task_id"] == "mfs-0001"
    assert row["tool_calls_count"] == 1
    assert row["reward"] == 1
