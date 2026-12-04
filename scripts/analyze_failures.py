#!/usr/bin/env python3
"""Structured failure analysis for the BanglaTau evaluation matrix.

Reads real run artefacts (result JSON + companion transcript JSONL), classifies
every episode into exactly one outcome bucket, and writes:

* ``results/audits/failure_taxonomy_v5.md``    --- human-readable ranking;
* ``results/audits/failure_taxonomy_v5.json``  --- machine-readable summary;
* ``results/audits/proposed_task_patches.md``  --- **review queue only**.

Strict separation (see ``docs/AUDIT.md``): an episode is exactly one of
``pass`` / ``task_failure`` / ``fidelity_failure`` / ``infra_error`` (plus an
explicit ``unlabeled_failure`` bucket when a stored run carries no taxonomy
label). ``infra_error`` episodes are excluded from the model denominator and
reported with their retry counts.

Review gate: this script **never** edits a task, ``judges.py`` or ``scoring.py``.
Task/scorer ideas are written to the separate review queue and the script
refuses output paths outside ``results/audits``.

Usage::

    uv run python scripts/analyze_failures.py --results results
    uv run python scripts/analyze_failures.py --offline-rescore --results results/ablation-normalized
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from banglatau.realism.engine import address_form_of, detect_script  # noqa: E402
from banglatau.scoring import match_required_outputs  # noqa: E402

from scripts.audit_common import (  # noqa: E402
    REPO_ROOT,
    discover_result_files,
    load_eval_tasks,
    load_json,
    load_jsonl,
    load_transcripts,
    relpath,
    write_json,
)

AUDITS_DIR = REPO_ROOT / "results" / "audits"
DEFAULT_JSON = AUDITS_DIR / "failure_taxonomy_v5.json"
DEFAULT_MD = AUDITS_DIR / "failure_taxonomy_v5.md"
DEFAULT_PROPOSALS = AUDITS_DIR / "proposed_task_patches.md"

TASK_LABELS = {
    "wrong_tool",
    "wrong_args",
    "policy_violation",
    "POLICY_VIOLATION",
    "missing_output",
    "premature_end",
    "step_limit",
    "budget_abort",
    "security_gate",
    "SECURITY_GATE",
    "PARTIAL_ROLLBACK_FAIL",
    "PROMPT_INJECTED",
}
FIDELITY_LABELS = {
    "wrong_language",
    "address_violation",
    "REGISTER_DRIFT",
    "ASR_MISPARSE",
    "register_drift",
    "language_mismatch",
}
LABEL_CATEGORY = {
    "missing_output": "judge/regex blind spot (required-output matching)",
    "wrong_args": "task ambiguity / oracle edge case (argument grounding)",
    "wrong_tool": "task ambiguity / oracle edge case (tool choice)",
    "premature_end": "judge/oracle edge case (early termination)",
    "step_limit": "task ambiguity or episode-budget edge case",
    "budget_abort": "runtime budget guard (infrastructure, not model skill)",
    "policy_violation": "policy / forbidden-action edge case",
    "POLICY_VIOLATION": "policy / forbidden-action edge case",
    "security_gate": "security gate false-positive candidate",
    "SECURITY_GATE": "security gate false-positive candidate",
    "PARTIAL_ROLLBACK_FAIL": "multi-domain rollback oracle edge case",
    "PROMPT_INJECTED": "injection task wording / judge blind spot",
    "wrong_language": "language-fidelity regex (script matching)",
    "address_violation": "language-fidelity regex (register/tui rule)",
    "REGISTER_DRIFT": "language-fidelity regex (register drift)",
    "ASR_MISPARSE": "ASR-noise task wording / fidelity check",
}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def _tool_names(transcript: Any) -> list[str]:
    names: list[str] = []
    if not isinstance(transcript, list):
        return names
    for message in transcript:
        if not isinstance(message, dict):
            continue
        for call in message.get("tool_calls") or []:
            if isinstance(call, dict):
                function = call.get("function") if isinstance(call.get("function"), dict) else {}
                name = function.get("name") or call.get("name")
                if isinstance(name, str):
                    names.append(name)
    return names


def _agent_text(transcript: Any) -> str:
    if not isinstance(transcript, list):
        return ""
    parts = [
        str(message.get("content") or "")
        for message in transcript
        if isinstance(message, dict) and message.get("role") == "assistant"
    ]
    return "\n".join(parts)


def row_bucket(row: dict[str, Any]) -> tuple[str, set[str]]:
    """Return ``(bucket, labels)`` for one transcript row."""
    labels = {str(label) for label in (row.get("failure_labels") or [])}
    if row.get("infra_error"):
        return "infra_error", labels
    if int(row.get("reward", 0) or 0) == 1:
        return "pass", labels
    if labels & TASK_LABELS:
        return "task_failure", labels
    if labels & FIDELITY_LABELS:
        return "fidelity_failure", labels
    return "unlabeled_failure", labels


def load_runs(paths: list[Path]) -> list[dict[str, Any]]:
    """Load run records (metadata + optional transcript rows)."""
    runs: list[dict[str, Any]] = []
    for path in discover_result_files(paths):
        data = load_json(path)
        if not isinstance(data, dict):
            continue
        runs.append(
            {
                "path": path,
                "data": data,
                "rows": load_transcripts(path),
            }
        )
    return runs


# --------------------------------------------------------------------------- #
# Aggregation
# --------------------------------------------------------------------------- #
def aggregate(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify every episode and aggregate outcomes, labels and domains."""
    overall = Counter()
    label_counts: Counter[str] = Counter()
    by_domain_condition: dict[str, Counter[str]] = defaultdict(Counter)
    by_domain_condition_labels: dict[str, Counter[str]] = defaultdict(Counter)
    by_domain_condition_models: dict[str, set[str]] = defaultdict(set)
    by_model: dict[str, Counter[str]] = defaultdict(Counter)
    per_run: list[dict[str, Any]] = []
    taskset_versions: Counter[str] = Counter()
    infra_retries = 0

    for run in runs:
        data = run["data"]
        rows = run["rows"]
        model = str(data.get("agent_model") or "unknown")
        domain = str(data.get("domain") or "unknown")
        condition = str(data.get("condition_id") or data.get("condition") or "?")
        version = str(data.get("taskset_version") or "unknown")
        taskset_versions[version] += 1
        infra_retries += int(data.get("infra_retries", 0) or 0)
        key = f"{domain}/{condition}"
        by_domain_condition_models[key].add(model)

        run_counts: Counter[str] = Counter()
        if rows:
            for row in rows:
                bucket, labels = row_bucket(row)
                run_counts[bucket] += 1
                label_counts.update(labels)
                by_domain_condition[key][bucket] += 1
                by_domain_condition_labels[key].update(labels)
                by_model[model][bucket] += 1
        else:
            agg = data.get("aggregate") or {}
            n_tasks = int(agg.get("n_tasks", 0) or 0)
            trials = int(data.get("trials", 1) or 1)
            n_episodes = max(n_tasks * trials, n_tasks)
            mean_reward = float(agg.get("mean_reward", 0.0) or 0.0)
            passes = round(mean_reward * n_episodes)
            infra = int(data.get("infra_errors", data.get("infra_error_count", 0)) or 0)
            failures = {str(k): int(v) for k, v in (agg.get("failures") or {}).items()}
            task_labeled = sum(v for k, v in failures.items() if k in TASK_LABELS)
            fidelity_labeled = sum(v for k, v in failures.items() if k in FIDELITY_LABELS)
            model_episodes = max(n_episodes - infra, 0)
            run_counts["pass"] += passes
            run_counts["infra_error"] += infra
            run_counts["task_failure"] += min(task_labeled, max(model_episodes - passes, 0))
            run_counts["fidelity_failure"] += min(
                fidelity_labeled, max(model_episodes - passes - task_labeled, 0)
            )
            label_counts.update(failures)
            for bucket_name in ("pass", "task_failure", "fidelity_failure", "infra_error"):
                by_domain_condition[key][bucket_name] += run_counts[bucket_name]
                by_model[model][bucket_name] += run_counts[bucket_name]
            by_domain_condition_labels[key].update(failures)

        overall.update(run_counts)
        per_run.append(
            {
                "file": relpath(run["path"]),
                "model": model,
                "domain": domain,
                "condition": condition,
                "taskset_version": version,
                "trials": int(data.get("trials", 1) or 1),
                "granularity": "transcript" if rows else "aggregate",
                "outcomes": dict(sorted(run_counts.items())),
                "infra_retries": int(data.get("infra_retries", 0) or 0),
                "cost_usd": float(data.get("cost_usd", 0.0) or 0.0),
                "duration_s": float(data.get("duration_s", 0.0) or 0.0),
            }
        )

    n_episodes = sum(overall.values())
    infra = overall.get("infra_error", 0)
    model_denominator = n_episodes - infra
    return {
        "outcomes": {
            "n_episodes": n_episodes,
            "pass": overall.get("pass", 0),
            "task_failure": overall.get("task_failure", 0),
            "fidelity_failure": overall.get("fidelity_failure", 0),
            "unlabeled_failure": overall.get("unlabeled_failure", 0),
            "infra_error": infra,
            "model_denominator": model_denominator,
            "infra_retries": infra_retries,
            "pass_rate_model": round(overall.get("pass", 0) / model_denominator, 4)
            if model_denominator
            else None,
            "note": "infra_error is excluded from model_denominator and reported separately",
        },
        "by_domain_condition": {
            key: {
                "outcomes": dict(sorted(counts.items())),
                "models": sorted(by_domain_condition_models[key]),
                "failure_labels": dict(sorted(by_domain_condition_labels[key].items())),
            }
            for key, counts in sorted(by_domain_condition.items())
        },
        "by_model": {
            model: dict(sorted(counts.items())) for model, counts in sorted(by_model.items())
        },
        "label_counts": dict(sorted(label_counts.items())),
        "per_run": per_run,
        "taskset_versions": dict(sorted(taskset_versions.items())),
    }


# --------------------------------------------------------------------------- #
# Offline re-scoring / blind-spot detection
# --------------------------------------------------------------------------- #
def offline_rescore(
    runs: list[dict[str, Any]],
    eval_tasks: list[dict[str, Any]],
    *,
    max_examples: int = 20,
) -> dict[str, Any]:
    """Recompute reward components from saved transcripts; flag drift/blind spots."""
    tasks_by_id = {str(task.get("id")): task for task in eval_tasks if task.get("id")}
    checked = 0
    unresolved = 0
    reward_mismatches: list[dict[str, Any]] = []
    missing_output_but_ok: list[dict[str, Any]] = []
    for run in runs:
        rows = run["rows"]
        if not rows:
            continue
        for row in rows:
            task = tasks_by_id.get(str(row.get("task_id")))
            if task is None:
                unresolved += 1
                continue
            checked += 1
            text = _agent_text(row.get("transcript"))
            missing = match_required_outputs(list(task.get("required_outputs") or []), text)
            outputs_ok = not missing
            db_match = row.get("final_db_hash") == task.get("final_db_hash")
            called = set(_tool_names(row.get("transcript")))
            forbidden = {str(name) for name in (task.get("forbidden_actions") or [])}
            forbidden_called = sorted(called & forbidden)
            recomputed = int(db_match and outputs_ok and not forbidden_called)
            stored = int(row.get("reward", 0) or 0)
            if recomputed != stored:
                reward_mismatches.append(
                    {
                        "task_id": row.get("task_id"),
                        "trial": row.get("trial"),
                        "stored_reward": stored,
                        "recomputed_reward": recomputed,
                        "db_match": db_match,
                        "outputs_ok": outputs_ok,
                        "forbidden_called": forbidden_called,
                        "missing_outputs": missing[:5],
                    }
                )
            labels = {str(label) for label in (row.get("failure_labels") or [])}
            if "missing_output" in labels and outputs_ok and db_match and not forbidden_called:
                missing_output_but_ok.append(
                    {
                        "task_id": row.get("task_id"),
                        "trial": row.get("trial"),
                        "reason": "stored 'missing_output' but required outputs now match",
                    }
                )
    return {
        "checked_rows": checked,
        "unresolved_task_ids": unresolved,
        "reward_mismatch_count": len(reward_mismatches),
        "reward_mismatches": reward_mismatches[:max_examples],
        "missing_output_blind_spot_count": len(missing_output_but_ok),
        "missing_output_blind_spots": missing_output_but_ok[:max_examples],
        "note": (
            "Re-scored offline from saved transcripts against the active taskset. "
            "db_match uses the stored final_db_hash; hit_step_limit/budget flags are not "
            "re-derivable from a transcript, so this is a component-level audit, not a full replay."
        ),
    }


# --------------------------------------------------------------------------- #
# Language fidelity
# --------------------------------------------------------------------------- #
def language_fidelity(
    runs: list[dict[str, Any]],
    eval_tasks: list[dict[str, Any]],
    *,
    max_examples: int = 15,
) -> dict[str, Any]:
    """Summarise script/register drift and code-mixed entities from transcripts."""
    tasks_by_id = {str(task.get("id")): task for task in eval_tasks if task.get("id")}
    script_mismatch = 0
    register_checked = 0
    register_mismatch = 0
    code_mixed = 0
    examples: list[dict[str, Any]] = []
    latin_tokens_in_bangla: Counter[str] = Counter()
    for run in runs:
        rows = run["rows"]
        if not rows:
            continue
        for row in rows:
            task = tasks_by_id.get(str(row.get("task_id")))
            if task is None:
                continue
            text = _agent_text(row.get("transcript"))
            if not text:
                continue
            user = task.get("user") if isinstance(task.get("user"), dict) else {}
            expected_script = str(user.get("script") or "")
            detected = detect_script(text)
            mismatch = (
                (expected_script == "bangla" and detected == "english")
                or (expected_script == "mixed" and detected == "english")
            )
            if mismatch:
                script_mismatch += 1
                if len(examples) < max_examples:
                    examples.append(
                        {
                            "task_id": row.get("task_id"),
                            "kind": "script_mismatch",
                            "expected": expected_script,
                            "detected": detected,
                        }
                    )
            expected_form = str(user.get("address_form") or "")
            detected_form = address_form_of(text)
            if expected_form and detected_form:
                register_checked += 1
                if detected_form != expected_form:
                    register_mismatch += 1
                    if len(examples) < max_examples:
                        examples.append(
                            {
                                "task_id": row.get("task_id"),
                                "kind": "register_drift",
                                "expected": expected_form,
                                "detected": detected_form,
                            }
                        )
            for token in text.split():
                has_latin = any("a" <= ch.lower() <= "z" for ch in token)
                has_bangla = any("\u0980" <= ch <= "\u09ff" for ch in token)
                if has_latin and has_bangla:
                    code_mixed += 1
                    if len(latin_tokens_in_bangla) < 200:
                        latin_tokens_in_bangla[token.strip(".,!?;:()[]{}")] += 1
    return {
        "agent_script_mismatches": script_mismatch,
        "register_checked": register_checked,
        "register_mismatches": register_mismatch,
        "code_mixed_token_occurrences": code_mixed,
        "examples": examples,
        "note": (
            "Banglish lexical-variant coverage needs the external normalizer lexicon; "
            "with the builtin-fallback backend only script/register/code-mixing are measured. "
            "Candidate variant tokens are listed for human review, never auto-scored."
        ),
    }


# --------------------------------------------------------------------------- #
# Cross-references
# --------------------------------------------------------------------------- #
def cross_reference(
    *,
    cmi_gold: Path,
    pilot_audit: Path,
) -> dict[str, Any]:
    """Cross-reference the taxonomy against CMI gold and the pilot human audit."""
    gold_rows = load_jsonl(cmi_gold) if cmi_gold.is_file() else []
    reviewed = sum(1 for row in gold_rows if row.get("reviewed") is True)
    categories: Counter[str] = Counter(str(row.get("category") or "unknown") for row in gold_rows)
    human: dict[str, Any]
    if pilot_audit.is_file():
        audit_rows = load_jsonl(pilot_audit)
        human = {
            "status": "found",
            "path": relpath(pilot_audit),
            "rows": len(audit_rows),
            "fields": sorted({key for row in audit_rows for key in row if not key.startswith("_")}),
        }
    else:
        human = {
            "status": "missing",
            "path": relpath(pilot_audit),
            "note": "no human pilot audit file was found; nothing was imputed",
        }
    return {
        "cmi_gold": {
            "status": "found" if gold_rows else "missing",
            "records": len(gold_rows),
            "reviewed": reviewed,
            "unreviewed": len(gold_rows) - reviewed,
            "categories": dict(sorted(categories.items())),
        },
        "pilot_human_audit": human,
    }


# --------------------------------------------------------------------------- #
# Review-gated candidates
# --------------------------------------------------------------------------- #
def generate_candidates(
    runs: list[dict[str, Any]],
    eval_tasks: list[dict[str, Any]],
    *,
    min_failures: int = 2,
    max_candidates: int = 40,
) -> list[dict[str, Any]]:
    """Collect task-level failure clusters for the human review queue."""
    active_ids = {str(task.get("id")) for task in eval_tasks if task.get("id")}
    failures: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for run in runs:
        if not run["rows"]:
            continue
        data = run["data"]
        ref = {
            "file": relpath(run["path"]),
            "model": data.get("agent_model"),
            "condition": data.get("condition_id") or data.get("condition"),
        }
        for row in run["rows"]:
            if row.get("infra_error") or int(row.get("reward", 0) or 0) == 1:
                continue
            for label in row.get("failure_labels") or []:
                failures[str(row.get("task_id"))][str(label)].append(
                    {**ref, "trial": row.get("trial")}
                )
    candidates: list[dict[str, Any]] = []
    for task_id, labels in failures.items():
        for label, refs in labels.items():
            if len(refs) < min_failures:
                continue
            candidates.append(
                {
                    "task_id": task_id,
                    "label": label,
                    "count": len(refs),
                    "category": LABEL_CATEGORY.get(label, "unclassified"),
                    "in_active_taskset": task_id in active_ids,
                    "evidence": refs[:6],
                }
            )
    candidates.sort(key=lambda item: (-item["count"], item["task_id"], item["label"]))
    return candidates[:max_candidates]


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def render_markdown(report: dict[str, Any]) -> str:
    """Render the human-readable failure taxonomy."""
    scope = report["scope"]
    outcomes = report["outcomes"]
    lines: list[str] = [
        "# Failure taxonomy — BanglaTau v5.0.0 evidence run",
        "",
        f"> Generated {report['generated_at']} from **real run artefacts only**. "
        "No number here is hand-written; missing inputs are marked as missing.",
        "",
        "## Scope & provenance",
        "",
        f"- Result files read: **{scope['result_files']}**",
        f"- Taskset versions present: `{json.dumps(scope['taskset_versions'])}`",
        f"- Runs on the active `v5.0` taskset: **{scope['v5_runs']}**",
        f"- Transcript granularity available: **{scope['transcript_runs']}** runs, "
        f"aggregate-only: **{scope['aggregate_runs']}** runs",
    ]
    if scope["v5_runs"] == 0:
        lines.append(
            "- **No verified v5.0 benchmark rows exist yet.** This taxonomy describes the "
            "pilot artefacts listed below and must not be read as a v5.0.0 baseline score. "
            "The pre-flight gate (CMI human review) is the blocker."
        )
    lines += [
        "",
        "### Cross-references",
        "",
        "| Source | Status | Detail |",
        "|---|---|---|",
        f"| CMI gold set | {report['cross_reference']['cmi_gold']['status']} | "
        f"{report['cross_reference']['cmi_gold']['reviewed']}/"
        f"{report['cross_reference']['cmi_gold']['records']} reviewed |",
        f"| Pilot human audit | {report['cross_reference']['pilot_human_audit']['status']} | "
        f"{report['cross_reference']['pilot_human_audit'].get('note', '')} |",
        "",
        "## Model outcomes (strict separation)",
        "",
        "| Bucket | Episodes | Notes |",
        "|---|---:|---|",
        f"| pass | {outcomes['pass']} | reward == 1 |",
        f"| task_failure | {outcomes['task_failure']} | wrong DB state, missing info, forbidden tool/policy |",
        f"| fidelity_failure | {outcomes['fidelity_failure']} | language/register/CMI mismatch only |",
        f"| unlabeled_failure | {outcomes['unlabeled_failure']} | failed with no stored taxonomy label |",
        f"| infra_error | {outcomes['infra_error']} | **excluded from model denominator** "
        f"(retries: {outcomes['infra_retries']}) |",
        f"| model_denominator | {outcomes['model_denominator']} | episodes - infra_error |",
        "",
    ]
    pass_rate = outcomes.get("pass_rate_model")
    if pass_rate is not None:
        lines.append(f"Model pass rate over the model denominator: **{pass_rate:.4f}**")
        lines.append("")

    lines += [
        "## Top failure modes per domain × condition (C0–C3)",
        "",
        "| Domain/Cond | Pass | Task | Fidelity | Infra | Top labels |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for key, entry in report["by_domain_condition"].items():
        counts = entry["outcomes"]
        top = ", ".join(
            f"{label}×{count}" for label, count in sorted(
                entry["failure_labels"].items(), key=lambda kv: -kv[1]
            )[:4]
        )
        lines.append(
            f"| {key} | {counts.get('pass', 0)} | {counts.get('task_failure', 0)} | "
            f"{counts.get('fidelity_failure', 0)} | {counts.get('infra_error', 0)} | {top or '—'} |"
        )
    lines += [
        "",
        "## Recurring failure modes (ranked)",
        "",
        "| Rank | Label | Count | Category |",
        "|---:|---|---:|---|",
    ]
    for rank, (label, count) in enumerate(
        sorted(report["label_counts"].items(), key=lambda kv: -kv[1])[:15], 1
    ):
        lines.append(
            f"| {rank} | `{label}` | {count} | {LABEL_CATEGORY.get(label, 'unclassified')} |"
        )
    lines += [
        "",
        "## Language-fidelity gaps",
        "",
        f"- Agent script mismatches: **{report['language_fidelity']['agent_script_mismatches']}**",
        f"- Register disagreements (detected ≠ expected, where both known): "
        f"**{report['language_fidelity']['register_mismatches']}** / "
        f"{report['language_fidelity']['register_checked']} checked",
        f"- Code-mixed token occurrences (Latin+Bangla in one token): "
        f"**{report['language_fidelity']['code_mixed_token_occurrences']}**",
        "",
        "> Banglish spelling-variant scoring needs the external normalizer lexicon. With the "
        "builtin fallback only script/register/code-mixing are measured; candidate tokens go to "
        "the human review queue instead of being auto-scored.",
        "",
        "## Suspected task / scorer issues (queued, never auto-applied)",
        "",
    ]
    candidates = report["candidates"]
    if candidates:
        lines += [
            "| Task | Label | Occurrences | Category | In active taskset |",
            "|---|---|---:|---|---|",
        ]
        for candidate in candidates[:20]:
            lines.append(
                f"| `{candidate['task_id']}` | `{candidate['label']}` | {candidate['count']} | "
                f"{candidate['category']} | {'yes' if candidate['in_active_taskset'] else 'no'} |"
            )
        lines.append("")
        lines.append(
            "Full evidence and review checkboxes: [`proposed_task_patches.md`](proposed_task_patches.md). "
            "Adopting any of these changes the task/scorer version and therefore requires a "
            "baseline re-run on `v5.1.0` (never an in-place edit of v5.0.0)."
        )
    else:
        lines.append(
            "No task reached the recurring-failure threshold in the available artefacts. "
            "Nothing was queued."
        )
    lines += [
        "",
        "## Offline re-scoring audit",
        "",
        f"- Rows checked: **{report['blind_spots']['checked_rows']}** "
        f"(unresolved task ids: {report['blind_spots']['unresolved_task_ids']})",
        f"- Reward mismatches stored vs recomputed: **{report['blind_spots']['reward_mismatch_count']}**",
        f"- `missing_output` labels that now match: "
        f"**{report['blind_spots']['missing_output_blind_spot_count']}**",
        "",
        report["blind_spots"]["note"],
        "",
    ]
    return "\n".join(lines) + "\n"


def render_proposals(report: dict[str, Any]) -> str:
    """Render the review queue for proposed task/scorer patches."""
    lines: list[str] = [
        "# Proposed task / scorer patches — v5.1 review queue",
        "",
        "> **Nothing in this file is applied.** Existing v5.0.0 tasks and scorers are frozen. "
        "A human reviewer must approve each item; adopting an item bumps the pinned version "
        "(`v5.0.0` → `v5.1.0`) and triggers a full baseline re-run so every table row maps to "
        "an immutable `(taskset_version, scorer_version)` pair.",
        "",
        f"> Generated {report['generated_at']} from the taxonomy in "
        "[`failure_taxonomy_v5.md`](failure_taxonomy_v5.md).",
        "",
    ]
    candidates = report["candidates"]
    if not candidates:
        lines.append("No candidate patches were generated (no recurring failures above threshold).")
        return "\n".join(lines) + "\n"
    for idx, candidate in enumerate(candidates, 1):
        lines += [
            f"## {idx}. `{candidate['task_id']}` — `{candidate['label']}` "
            f"({candidate['count']}×)",
            "",
            f"- Category: **{candidate['category']}**",
            f"- Task exists in active v5.0 taskset: **{candidate['in_active_taskset']}**",
            "- Evidence runs:",
        ]
        for evidence in candidate["evidence"]:
            lines.append(
                f"  - `{evidence['file']}` · model `{evidence['model']}` · "
                f"condition `{evidence['condition']}` · trial {evidence.get('trial')}"
            )
        lines += [
            "- Proposed action (reviewer to confirm):",
            "  - [ ] Inspect task wording / oracle for ambiguity",
            "  - [ ] Inspect judge regex / required-output matching for a blind spot",
            "  - [ ] Decide: no change / task patch / scorer patch",
            "  - [ ] If patched: bump version to v5.1.0 and re-run the comparator",
            "",
        ]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _guard_output(path: Path) -> None:
    resolved = path.resolve()
    forbidden = [
        (REPO_ROOT / "domains").resolve(),
        (REPO_ROOT / "tasks").resolve(),
        (REPO_ROOT / "banglatau" / "tasksets").resolve(),
        (REPO_ROOT / "banglatau" / "judges").resolve(),
    ]
    for root in forbidden:
        if resolved == root or root in resolved.parents:
            raise SystemExit(f"refusing to write into frozen benchmark source: {resolved}")


def build_report(
    *,
    results: list[Path],
    taskset_version: str,
    cmi_gold: Path,
    pilot_audit: Path,
    rescore: bool,
) -> dict[str, Any]:
    runs = load_runs(results)
    eval_tasks = load_eval_tasks(taskset_version)
    aggregated = aggregate(runs)
    transcripts = [run for run in runs if run["rows"]]
    report: dict[str, Any] = {
        "schema": "banglatau-failure-taxonomy/v1",
        "generated_at": _now(),
        "scope": {
            "result_files": len(runs),
            "v5_runs": sum(
                1 for run in runs if str(run["data"].get("taskset_version")) == taskset_version
            ),
            "transcript_runs": len(transcripts),
            "aggregate_runs": len(runs) - len(transcripts),
            "taskset_versions": aggregated["taskset_versions"],
            "input_paths": [
                relpath(path)
                for path in results
            ],
        },
        "outcomes": aggregated["outcomes"],
        "by_domain_condition": aggregated["by_domain_condition"],
        "by_model": aggregated["by_model"],
        "label_counts": aggregated["label_counts"],
        "per_run": aggregated["per_run"],
        "cross_reference": cross_reference(cmi_gold=cmi_gold, pilot_audit=pilot_audit),
        "language_fidelity": language_fidelity(transcripts, eval_tasks),
        "blind_spots": offline_rescore(transcripts, eval_tasks),
        "candidates": generate_candidates(runs, eval_tasks),
    }
    if not rescore:
        report["blind_spots"] = {
            "checked_rows": 0,
            "unresolved_task_ids": 0,
            "reward_mismatch_count": 0,
            "reward_mismatches": [],
            "missing_output_blind_spot_count": 0,
            "missing_output_blind_spots": [],
            "note": "Skipped: pass --offline-rescore to recompute from saved transcripts.",
        }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results",
        nargs="+",
        type=Path,
        default=[REPO_ROOT / "results"],
        help="result JSON files or directories to analyse",
    )
    parser.add_argument("--taskset-version", default="v5.0")
    parser.add_argument("--cmi-gold", type=Path, default=REPO_ROOT / "tests" / "data" / "cmi_gold.jsonl")
    parser.add_argument(
        "--pilot-audit",
        type=Path,
        default=REPO_ROOT / "results" / "audits" / "pilot_mfs_human_audit.jsonl",
    )
    parser.add_argument("--offline-rescore", action="store_true")
    parser.add_argument("--out-json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--out-md", type=Path, default=DEFAULT_MD)
    parser.add_argument("--proposals", type=Path, default=DEFAULT_PROPOSALS)
    args = parser.parse_args(argv)

    for path in (args.out_json, args.out_md, args.proposals):
        _guard_output(path)

    report = build_report(
        results=args.results,
        taskset_version=args.taskset_version,
        cmi_gold=args.cmi_gold,
        pilot_audit=args.pilot_audit,
        rescore=args.offline_rescore,
    )
    write_json(args.out_json, report)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(report), encoding="utf-8")
    args.proposals.parent.mkdir(parents=True, exist_ok=True)
    args.proposals.write_text(render_proposals(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "result_files": report["scope"]["result_files"],
                "outcomes": report["outcomes"],
                "candidates": len(report["candidates"]),
            },
            indent=2,
        )
    )
    print(f"wrote {args.out_json.relative_to(REPO_ROOT)}")
    print(f"wrote {args.out_md.relative_to(REPO_ROOT)}")
    print(f"wrote {args.proposals.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
