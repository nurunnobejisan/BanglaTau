"""Compile real evaluation results into a JSON dataset for the web arena.

Reads every valid result file under ``results/`` (plus its transcript JSONL
files) and emits a single structured document:

- taskset metadata (frozen v2.0 manifest),
- per-model x per-condition x per-domain metrics from ``result.aggregate``,
- failure-taxonomy counts,
- a capped sample of real episode trajectories for the replay player.

Missing / unrun cells are emitted as ``null`` — nothing is ever fabricated.

Run:  ``banglatau export-web --out web/public/data/banglatau-data.json``
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from banglatau.paths import results_dir
from banglatau.tasksets import load_manifest

__all__ = ["collect_results", "collect_trajectories", "export_web"]

_SKIP_NAMES = {"leaderboard.json", "summary.csv", "LEADERBOARD.md"}
_CONDITION_IDS = ("C0", "C1", "C2", "C3")
_MAX_TRAJECTORIES = 40
_MAX_TURNS_IN_TRAJECTORY = 24


def _is_result_file(path: Path) -> bool:
    if path.name in _SKIP_NAMES or path.name.endswith(".transcripts.jsonl"):
        return False
    if path.suffix != ".json":
        return False
    if "invalid" in path.parts:
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return False
    if not isinstance(data, dict):
        return False
    if data.get("simulator_noncompliant"):
        # user simulator broke its language profile -> metrics are meaningless
        return False
    if data.get("dry_run"):
        return False
    return "aggregate" in data and "agent_model" in data


def collect_results(paths: list[Path]) -> list[dict[str, Any]]:
    """Load every valid result JSON under ``paths`` (files or directories)."""
    results: list[dict[str, Any]] = []
    seen: set[Path] = set()
    for base in paths:
        if base.is_file():
            candidates = [base]
        elif base.is_dir():
            candidates = sorted(base.rglob("*.json"))
        else:
            continue
        for path in candidates:
            if path in seen or not _is_result_file(path):
                continue
            seen.add(path)
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                continue
            data["_source"] = str(path)
            results.append(data)
    return results


def collect_trajectories(
    paths: list[Path], limit: int = _MAX_TRAJECTORIES
) -> list[dict[str, Any]]:
    """Read per-episode transcripts (``*.transcripts.jsonl``) for replay."""
    out: list[dict[str, Any]] = []
    for base in paths:
        if base.is_dir():
            candidates = sorted(base.rglob("*.transcripts.jsonl"))
        elif base.is_file() and base.name.endswith(".transcripts.jsonl"):
            candidates = [base]
        else:
            continue
        for path in candidates:
            if "invalid" in path.parts:
                continue
            # sibling result file carries model/condition metadata
            meta_path = Path(str(path).replace(".transcripts.jsonl", ".json"))
            meta: dict[str, Any] = {}
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                    meta = {}
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                if len(out) >= limit:
                    return out
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                turns = obj.get("transcript") or []
                if len(turns) > _MAX_TURNS_IN_TRAJECTORY:
                    turns = [*turns[:_MAX_TURNS_IN_TRAJECTORY], {"role": "system", "content": f"… ({len(turns)} turns total, truncated)"}]
                out.append(
                    {
                        "source": meta.get("agent_model", path.stem),
                        "domain": meta.get("domain"),
                        "condition_id": meta.get("condition_id"),
                        "agent_model": meta.get("agent_model"),
                        "user_model": meta.get("user_model"),
                        "task_id": obj.get("task_id"),
                        "trial": obj.get("trial"),
                        "reward": obj.get("reward"),
                        "failure_labels": obj.get("failure_labels") or [],
                        "normalize_banglish": bool(
                            obj.get(
                                "normalize_banglish",
                                meta.get("normalize_banglish", False),
                            )
                        ),
                        "final_db_hash": obj.get("final_db_hash"),
                        "transcript": turns,
                        "tool_log": obj.get("tool_log") or [],
                    }
                )
    return out


def export_web(
    paths: list[Path] | None = None,
    out: Path | None = None,
) -> Path:
    """Build the web dataset from real results; unrun cells stay ``null``."""
    bases = paths or [results_dir()]
    results = collect_results(bases)
    trajectories = collect_trajectories(bases)

    # group by (agent, user): each group has one entry per condition per domain
    models: dict[tuple[str, str], dict[str, Any]] = {}
    for res in results:
        agg = res.get("aggregate") or {}
        key = (str(res.get("agent_model")), str(res.get("user_model")))
        entry = models.setdefault(
            key,
            {
                "model": res.get("agent_model"),
                "user_model": res.get("user_model"),
                "scope": "pilot",
                "conditions": {},
            },
        )
        cond = {
            "condition_id": res.get("condition_id"),
            "domain": res.get("domain"),
            "run_id": res.get("run_id"),
            "created_at": res.get("created_at"),
            "n_tasks": agg.get("n_tasks"),
            "n_trials": agg.get("n_trials"),
            "pass_hat": agg.get("pass_hat") or {},
            "mean_reward": agg.get("mean_reward"),
            "failures": agg.get("failures") or {},
            "fidelity": agg.get("fidelity") or {},
            "simulator_compliance": agg.get("simulator_compliance"),
            "mean_runtime_cmi": agg.get("mean_runtime_cmi"),
            "cost_usd": res.get("cost_usd"),
            "dry_run": res.get("dry_run"),
            "taskset_version": res.get("taskset_version"),
            "normalize_banglish": bool(res.get("normalize_banglish", False)),
            "source": res.get("_source"),
        }
        slot = f"{res.get('condition_id')}:{res.get('domain')}"
        entry["conditions"][slot] = cond

    try:
        manifest = load_manifest("v2.0")
        taskset = {
            "version": manifest["version"],
            "total_tasks": manifest["total_tasks"],
            "per_domain_counts": manifest["per_domain_counts"],
        }
    except Exception:
        taskset = {"version": None, "total_tasks": None, "per_domain_counts": {}}

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "taskset": taskset,
        "condition_legend": {
            "C0": "English user · English policy",
            "C1": "Bangla user · English policy",
            "C2": "Banglish (noisy) user · English policy",
            "C3": "Bangla user · Bangla policy + tools",
        },
        "models": list(models.values()),
        "trajectories": trajectories,
        "notes": (
            "Every number is generated from results/*.json produced by "
            "`banglatau run`; null means not measured yet. Nothing is fabricated."
        ),
    }

    dest = out or (results_dir() / "web-data.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    dest.write_text(text, encoding="utf-8")
    if out is None:
        web_json = results_dir().parent / "web" / "public" / "data" / "banglatau-data.json"
        if web_json.parent.is_dir():
            web_json.write_text(text, encoding="utf-8")
    return dest
