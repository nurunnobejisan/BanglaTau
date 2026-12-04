#!/usr/bin/env python3
"""Freeze a reproducibility evidence bundle for BanglaTau v5.0.0.

Assembles ``results/releases/v5.0.0-evidence/`` from **real artefacts only**:

* ``manifest.json``        --- pinned taskset/scorer identity, CMI + leakage
  hashes, git commit, per-model digests, gate status;
* ``summary_metrics.json`` --- the single source of truth for every table (the
  full ``pass@1`` / ``pass^1..4`` matrix, 95% bootstrap CIs, failure breakdown,
  runtime/budget metadata);
* ``summary_metrics.csv``;
* ``reproduce.sh``         --- verify checksums, replay oracle, re-score saved
  trajectories offline (no live model inference);
* ``paper_tables_v5.tex``, ``macros_v5.tex``, ``hf_dataset_card_draft.md``;
* ``CHECKSUMS.sha256``.

Sync policy (guardrails):

* ``results/LEADERBOARD.md`` is regenerated **from** ``summary_metrics.json``.
* Paper tables and the HF card are written as *drafts inside the bundle*. The
  tracked ``paper/generated/`` and ``hf/`` files are only overwritten with
  ``--force-gated-sync`` because doing so is part of the gated release (#20).
* Unrun matrix cells are ``null`` with ``status: not_run`` — never filled in.

Usage::

    uv run python scripts/freeze_evidence.py
    uv run python scripts/freeze_evidence.py --results results \\
        --pilot-results results/ablation-normalized
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from banglatau.judges.judges import compute_pass_hat_k  # noqa: E402
from banglatau.metrics.stats import bootstrap_ci  # noqa: E402

from scripts.analyze_failures import load_runs, row_bucket  # noqa: E402
from scripts.audit_common import (  # noqa: E402
    REPO_ROOT,
    load_json,
    load_taskset_manifest,
    relpath,
    sha256_file_hex,
    write_json,
)
from scripts.preflight_gate import (  # noqa: E402
    CMI_MANIFEST_PATH,
    DEFAULT_MODELS,
    MATRIX,
    SCORER_FILES,
    current_identity,
    git_state,
    run_gate,
)

DEFAULT_OUT = REPO_ROOT / "results" / "releases" / "v5.0.0-evidence"
DEFAULT_LEAKAGE = REPO_ROOT / "results" / "audits" / "leakage_audit_report.json"
EXPECTED_DOMAINS = ("mfs", "fcommerce", "bank", "telecom")
EXPECTED_CONDITIONS = ("C0", "C1", "C2", "C3")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- #
# Inputs
# --------------------------------------------------------------------------- #
def load_unique_runs(paths: list[Path]) -> list[dict[str, Any]]:
    """Load result runs, de-duplicated by ``run_id`` (preferring transcripts)."""
    runs = load_runs(paths)
    by_id: dict[str, dict[str, Any]] = {}
    for run in runs:
        run_id = str(run["data"].get("run_id") or run["path"])
        current = by_id.get(run_id)
        if current is None or (current["rows"] is None and run["rows"] is not None):
            by_id[run_id] = run
    return list(by_id.values())


def _model_name(value: Any) -> str:
    name = str(value or "unknown")
    for prefix in ("ollama_chat/", "ollama/"):
        if name.startswith(prefix):
            name = name[len(prefix) :]
    return name


def ollama_digests() -> dict[str, str]:
    """Return live ``ollama list`` digests (best effort, never fatal)."""
    try:
        completed = subprocess.run(  # fixed argv, no shell
            ["ollama", "list"],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    digests: dict[str, str] = {}
    for line in completed.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            digests[parts[0]] = parts[1]
    return digests


def collect_model_digests(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge model digests from result metadata and the live Ollama daemon."""
    observed: dict[str, dict[str, Any]] = {}
    for run in runs:
        data = run["data"]
        name = _model_name(data.get("agent_model"))
        entry = observed.setdefault(name, {"name": name, "digests": set(), "sources": set()})
        digest = data.get("agent_model_digest")
        if digest:
            entry["digests"].add(str(digest))
            entry["sources"].add("result metadata")
    live = ollama_digests()
    for name, digest in live.items():
        entry = observed.setdefault(name, {"name": name, "digests": set(), "sources": set()})
        entry["digests"].add(digest)
        entry["sources"].add("ollama list")
    models: list[dict[str, Any]] = []
    for name in sorted(observed):
        entry = observed[name]
        digests = sorted(entry["digests"])
        models.append(
            {
                "name": name,
                "digest": digests[0] if len(digests) == 1 else digests,
                "sources": sorted(entry["sources"]),
            }
        )
    return models


def _run_identity(run: dict[str, Any]) -> tuple[str, str, str]:
    data = run["data"]
    model = _model_name(data.get("agent_model"))
    domain = str(data.get("domain") or "unknown")
    condition = str(data.get("condition_id") or data.get("condition") or "?")
    return model, domain, condition


def _cell_from_run(run: dict[str, Any]) -> dict[str, Any]:
    """Compute one (model, domain, condition) cell from a run artefact."""
    data = run["data"]
    rows = run["rows"]
    trials = int(data.get("trials", 1) or 1)
    if rows:
        rewards_by_task: dict[str, list[int]] = defaultdict(list)
        buckets: dict[str, int] = defaultdict(int)
        for row in rows:
            bucket, _ = row_bucket(row)
            buckets[bucket] += 1
            # Strict separation: infrastructure failures are reported separately
            # and never enter the model skill denominator (pass@1 / pass^k / CI).
            if bucket == "infra_error":
                continue
            task_id = str(row.get("task_id"))
            rewards_by_task[task_id].append(int(row.get("reward", 0) or 0))
        pass_k_per_task: dict[str, dict[str, float]] = {
            task_id: compute_pass_hat_k(rewards) for task_id, rewards in rewards_by_task.items()
        }
        pass_hat: dict[str, float] = {}
        for k in (1, 2, 3, 4):
            values = [
                metrics[f"pass^{k}"]
                for metrics in pass_k_per_task.values()
                if f"pass^{k}" in metrics
            ]
            if values:
                pass_hat[f"pass^{k}"] = round(sum(values) / len(values), 4)
        task_pass1 = [
            sum(rewards) / len(rewards) for rewards in rewards_by_task.values() if rewards
        ]
        ci = bootstrap_ci(task_pass1) if task_pass1 else None
        episodes = sum(len(rewards) for rewards in rewards_by_task.values())
        pass_at_1 = pass_hat.get("pass^1") if pass_hat else None
        granularity = "transcript"
    else:
        agg = data.get("aggregate") or {}
        pass_hat = {
            str(key): float(value) for key, value in (agg.get("pass_hat") or {}).items()
        }
        n_tasks = int(agg.get("n_tasks", 0) or 0)
        stored_episodes = max(n_tasks * trials, n_tasks)
        infra_errors = int(data.get("infra_errors", data.get("infra_error_count", 0)) or 0)
        # Report model episodes only; infra is surfaced separately via failures.infra.
        episodes = max(stored_episodes - infra_errors, 0)
        mean_reward = float(agg.get("mean_reward", 0.0) or 0.0)
        pass_at_1 = round(mean_reward, 4)
        pass_hat.setdefault("pass^1", pass_at_1)
        failures = {str(k): int(v) for k, v in (agg.get("failures") or {}).items()}
        buckets = {
            "pass": round(mean_reward * episodes),
            "infra_error": infra_errors,
            "task_failure": sum(
                v for k, v in failures.items() if k in {"wrong_tool", "wrong_args", "policy_violation",
                "POLICY_VIOLATION", "missing_output", "premature_end", "step_limit", "budget_abort",
                "security_gate", "SECURITY_GATE", "PARTIAL_ROLLBACK_FAIL", "PROMPT_INJECTED"}
            ),
            "fidelity_failure": sum(
                v for k, v in failures.items() if k in {"wrong_language", "address_violation",
                "REGISTER_DRIFT", "ASR_MISPARSE", "register_drift", "language_mismatch"}
            ),
        }
        ci = None
        granularity = "aggregate"

    return {
        "model": _run_identity(run)[0],
        "domain": _run_identity(run)[1],
        "condition": _run_identity(run)[2],
        "taskset_version": str(data.get("taskset_version") or "unknown"),
        "n_tasks": int((data.get("aggregate") or {}).get("n_tasks", 0) or 0),
        "trials": trials,
        "episodes": episodes,
        "granularity": granularity,
        "pass_at_1": pass_at_1,
        "pass_hat": dict(sorted(pass_hat.items())),
        "ci95": (
            {"mean": ci.mean, "low": ci.ci_low, "high": ci.ci_high, "n": ci.n}
            if ci is not None
            else None
        ),
        "failures": {
            "task": buckets.get("task_failure", 0),
            "fidelity": buckets.get("fidelity_failure", 0),
            "unlabeled": buckets.get("unlabeled_failure", 0),
            "infra": buckets.get("infra_error", 0),
        },
        "infra_retries": int(data.get("infra_retries", 0) or 0),
        "duration_s": round(float(data.get("duration_s", 0.0) or 0.0), 2),
        "cost_usd": float(data.get("cost_usd", 0.0) or 0.0),
        "source": relpath(run["path"]),
    }


def build_cells(runs: list[dict[str, Any]], taskset_version: str) -> dict[str, Any]:
    """Group runs by model/domain/condition for one taskset version."""
    cells: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for run in runs:
        if str(run["data"].get("taskset_version")) != taskset_version:
            continue
        if bool(run["data"].get("dry_run")):
            continue
        cell = _cell_from_run(run)
        cells[cell["model"]].setdefault(cell["domain"], {})[cell["condition"]] = cell
    return {model: dict(domains) for model, domains in cells.items()}


def quarantine_train_artifacts(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return run artefacts that carry train provenance but are not held-out evals."""
    quarantined: list[dict[str, Any]] = []
    for run in runs:
        data = run["data"]
        if not any(key in data for key in ("train_dataset_version", "eval_split", "base_model_digest")):
            continue
        split = str(data.get("eval_split") or "")
        if split != "held_out_test":
            quarantined.append(
                {
                    "source": relpath(run["path"]),
                    "run_id": data.get("run_id"),
                    "eval_split": split or None,
                    "reason": "train/validation-split metrics must not enter benchmark tables",
                }
            )
    return quarantined


# --------------------------------------------------------------------------- #
# Evidence documents
# --------------------------------------------------------------------------- #
def build_manifest(
    *,
    runs: list[dict[str, Any]],
    taskset_version: str,
    gate: dict[str, Any],
    leakage_path: Path,
    cmi_manifest_path: Path,
    models_expected: list[str] | None = None,
) -> dict[str, Any]:
    identity = current_identity()
    taskset_manifest = REPO_ROOT / "banglatau" / "tasksets" / taskset_version / "manifest.json"
    leakage = load_json(leakage_path) if leakage_path.is_file() else None
    cmi = load_json(cmi_manifest_path) if cmi_manifest_path.is_file() else None
    return {
        "schema": "banglatau-evidence-manifest/v1",
        "created_at": _now(),
        "package_version": identity.get("package_version"),
        "git": git_state(),
        "taskset_version": identity.get("taskset_version"),
        "taskset_fingerprint_sha256": identity.get("taskset_fingerprint_sha256"),
        "taskset_manifest_sha256": f"sha256:{sha256_file_hex(taskset_manifest)}"
        if taskset_manifest.is_file()
        else None,
        "scorer_version": identity.get("package_version"),
        "scorer": {
            "judges_sha256": identity.get("judges_sha256"),
            "scoring_sha256": identity.get("scoring_sha256"),
            "files": {key: relpath(path) for key, path in SCORER_FILES.items()},
        },
        "cmi_gold_manifest": {
            "path": relpath(cmi_manifest_path)
            if cmi_manifest_path.is_file()
            else None,
            "sha256": f"sha256:{sha256_file_hex(cmi_manifest_path)}"
            if cmi_manifest_path.is_file()
            else None,
            "unreviewed_count": (cmi or {}).get("unreviewed_count") if isinstance(cmi, dict) else None,
        },
        "leakage_audit": {
            "path": relpath(leakage_path) if leakage_path.is_file() else None,
            "sha256": f"sha256:{sha256_file_hex(leakage_path)}"
            if leakage_path.is_file()
            else None,
            "leakage_detected": (leakage or {}).get("leakage_detected")
            if isinstance(leakage, dict)
            else None,
        },
        "models": _expected_model_entries(runs, models_expected),
        "matrix": MATRIX,
        "gate": {
            "gate_passed": gate.get("gate_passed"),
            "blocking": gate.get("blocking", []),
        },
        "quarantined_artifacts": quarantine_train_artifacts(runs),
        "budget_usd": 0.0,
    }


def _expected_model_entries(runs: list[dict[str, Any]], models_expected: list[str] | None) -> list[dict[str, Any]]:
    """Observed model digests for the matrix, plus any pinned-but-unmeasured model."""
    entries = collect_model_digests(runs)
    known = {str(entry.get("name")) for entry in entries}
    for name in models_expected or []:
        if str(name) not in known:
            entries.append({"name": str(name), "digest": None, "sources": ["expected_matrix"]})
    return sorted(entries, key=lambda entry: str(entry.get("name")))


def build_summary(
    *,
    verified_cells: dict[str, Any],
    pilot_cells: dict[str, Any],
    gate: dict[str, Any],
    models_expected: list[str],
    leakage: dict[str, Any] | None,
    taskset_version: str = "v5.0",
) -> dict[str, Any]:
    completed = sum(
        len(conditions)
        for domains in verified_cells.values()
        for conditions in domains.values()
    )
    expected = len(models_expected) * len(EXPECTED_DOMAINS) * len(EXPECTED_CONDITIONS)
    if completed == 0:
        status = "not_run"
    elif completed < expected:
        status = "partial"
    else:
        status = "complete"
    runtime = sum(
        cell["duration_s"]
        for domains in verified_cells.values()
        for conditions in domains.values()
        for cell in conditions.values()
    )
    pilot_runtime = sum(
        cell["duration_s"]
        for domains in pilot_cells.values()
        for conditions in domains.values()
        for cell in conditions.values()
    )
    return {
        "schema": "banglatau-summary-metrics/v1",
        "generated_at": _now(),
        "taskset_version": taskset_version,
        "scorer_version": current_identity().get("package_version"),
        "status": status,
        "gate": {
            "gate_passed": gate.get("gate_passed"),
            "blocking": gate.get("blocking", []),
        },
        "matrix_expectation": {
            "models": models_expected,
            "domains": list(EXPECTED_DOMAINS),
            "conditions": list(EXPECTED_CONDITIONS),
            "trials": MATRIX["trials"],
            "expected_cells": expected,
            "completed_cells": completed,
        },
        "models": verified_cells,
        "pilot": {
            "taskset_version": "v2.0",
            "label": "exploratory pilot — NOT the v5.0.0 benchmark; excluded from leaderboard",
            "models": pilot_cells,
        },
        "failure_breakdown_note": "infra counts are separate from model task/fidelity failures",
        "runtime_s": round(runtime, 2),
        "pilot_runtime_s": round(pilot_runtime, 2),
        "budget_usd": 0.0,
        "held_out_eval": {
            "status": "not_run",
            "requirement": (
                "Any BanglaTau-Train model must be evaluated on eval_split=held_out_test with "
                "train_dataset_version, base_model_digest, eval_taskset_version and "
                "leakage_audit_sha256 in run metadata; quarantined when leakage_detected."
            ),
            "leakage_audit_sha256": (leakage or {}).get("leakage_audit_sha256"),
            "leakage_detected": (leakage or {}).get("leakage_detected"),
        },
    }


def render_csv(summary: dict[str, Any]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        [
            "split",
            "model",
            "domain",
            "condition",
            "n_tasks",
            "trials",
            "pass@1",
            "pass^1",
            "pass^2",
            "pass^3",
            "pass^4",
            "ci95_low",
            "ci95_high",
            "task_failures",
            "fidelity_failures",
            "infra_errors",
            "infra_retries",
            "granularity",
            "duration_s",
            "budget_usd",
        ]
    )
    for split, models in (("v5.0", summary["models"]), ("pilot_v2.0", summary["pilot"]["models"])):
        for model, domains in models.items():
            for domain, conditions in domains.items():
                for condition, cell in conditions.items():
                    ci = cell.get("ci95") or {}
                    pass_hat = cell.get("pass_hat") or {}
                    writer.writerow(
                        [
                            split,
                            model,
                            domain,
                            condition,
                            cell.get("n_tasks"),
                            cell.get("trials"),
                            cell.get("pass_at_1"),
                            pass_hat.get("pass^1"),
                            pass_hat.get("pass^2"),
                            pass_hat.get("pass^3"),
                            pass_hat.get("pass^4"),
                            ci.get("low"),
                            ci.get("high"),
                            cell["failures"].get("task"),
                            cell["failures"].get("fidelity"),
                            cell["failures"].get("infra"),
                            cell.get("infra_retries"),
                            cell.get("granularity"),
                            cell.get("duration_s"),
                            cell.get("cost_usd"),
                        ]
                    )
    return buffer.getvalue()


def render_reproduce() -> str:
    return """#!/usr/bin/env bash
# BanglaTau v5.0.0 evidence reproduction — offline, $0.00 external spend.
#
# Verifies checksums, replays the oracle, and re-scores saved trajectories.
# Live model inference is NOT required and NOT invoked.
set -euo pipefail

EVIDENCE_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$EVIDENCE_DIR/../../.." && pwd)"
cd "$REPO_ROOT"

echo "==> [1/5] verify bundle checksums"
cd "$EVIDENCE_DIR"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum -c CHECKSUMS.sha256
else
  shasum -a 256 -c CHECKSUMS.sha256
fi
cd "$REPO_ROOT"

echo "==> [2/5] install pinned environment (offline wheels if cached)"
uv sync

echo "==> [3/5] verify frozen tasksets (hashes, counts, fingerprint)"
for v in v1.0 v3.0 v3.5 v4.0 v5.0; do
  uv run banglatau verify-taskset "$v"
done

echo "==> [4/5] replay the oracle (no model calls)"
uv run banglatau oracle --all

echo "==> [5/5] re-score saved trajectories offline"
uv run python scripts/analyze_failures.py --offline-rescore \\
  --results results \\
  --out-json results/audits/failure_taxonomy_v5.json \\
  --out-md results/audits/failure_taxonomy_v5.md \\
  --proposals results/audits/proposed_task_patches.md

echo "OK: evidence bundle verified and trajectories re-scored offline."
echo "Publishing (PyPI / Hugging Face / tags) remains gated by Issue #20."
"""


def render_paper_tables(summary: dict[str, Any]) -> str:
    def cell_value(model: dict[str, Any], domain: str, condition: str) -> str:
        cell = (model.get(domain) or {}).get(condition)
        if not cell:
            return "\\nodata"
        value = cell.get("pass_hat", {}).get("pass^1")
        if value is None:
            value = cell.get("pass_at_1")
        return "\\nodata" if value is None else f"{value:.3f}"

    models = summary["models"]
    model_names = sorted(models) if models else ["unmeasured"]
    lines = [
        "% Auto-generated from results/releases/v5.0.0-evidence/summary_metrics.json",
        "% Unrun cells are \\nodata (no fabrication).",
        "\\begin{tabular}{lcccc}",
        "\\toprule",
        "Model & C0 & C1 & C2 & C3 \\\\",
        "\\midrule",
    ]
    for model_name in model_names:
        cells = [
            cell_value(models.get(model_name, {}), "mfs", condition)
            for condition in EXPECTED_CONDITIONS
        ]
        lines.append(f"{model_name} (mfs) & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}", ""]
    return "\n".join(lines) + "\n"


def render_macros(summary: dict[str, Any]) -> str:
    status = summary["status"]
    completed = summary["matrix_expectation"]["completed_cells"]
    expected = summary["matrix_expectation"]["expected_cells"]
    return "\n".join(
        [
            "% Auto-generated from summary_metrics.json — do not hand-edit.",
            "\\newcommand{\\BanglaTauMatrixStatus}{" + status + "}",
            "\\newcommand{\\BanglaTauMatrixCompleted}{" + str(completed) + "}",
            "\\newcommand{\\BanglaTauMatrixExpected}{" + str(expected) + "}",
            "\\newcommand{\\BanglaTauBudgetUSD}{0.0}",
            "",
        ]
    )


def render_hf_card_draft(manifest: dict[str, Any], summary: dict[str, Any]) -> str:
    taskset = load_taskset_manifest("v5.0")
    counts = taskset.get("per_domain_counts") or {}
    rows = "\n".join(f"| `{name}` | {count} |" for name, count in sorted(counts.items()))
    return f"""# BanglaTau dataset card (draft)

> **NOT PUBLISHED.** This draft is generated inside the v5.0.0 evidence bundle and
> pushing it to Hugging Face is gated by Issue #20 (credentials + release approval).

- Package version: `{manifest['package_version']}`
- Taskset: `{manifest['taskset_version']}` (700 oracle-verified tasks)
- Scorer version: `{manifest['scorer_version']}`
- Benchmark status: **{summary['status']}** ({summary['matrix_expectation']['completed_cells']}
  of {summary['matrix_expectation']['expected_cells']} matrix cells measured)
- External spend: `${summary['budget_usd']:.2f}`

## Task inventory

| Suite | Tasks |
|---|---:|
{rows}

## Provenance

- Git commit: `{manifest['git'].get('commit')}`
- CMI gold manifest: `{manifest['cmi_gold_manifest'].get('sha256')}`
- Leakage audit: `{manifest['leakage_audit'].get('sha256')}` (leakage_detected =
  `{manifest['leakage_audit'].get('leakage_detected')}`)

No benchmark score is claimed until the gated v5.0.0 matrix completes.
"""


def render_leaderboard(summary: dict[str, Any]) -> str:
    lines = [
        "# BanglaTau leaderboard",
        "",
        "Generated from "
        "`results/releases/v5.0.0-evidence/summary_metrics.json` — do not hand-edit.",
        "",
    ]
    models = summary["models"]
    if not models:
        lines += [
            "> **No verified v5.0.0 results yet.** Every matrix cell is `Pending` until the",
            "> pre-flight gate (human CMI review, issue #30) passes and the 4-trial matrix runs.",
            "> Nothing in this file is hand-typed.",
            "",
        ]
    else:
        lines += [
            "| Model | Cond | Domain | pass^1 | pass^2 | pass^3 | pass^4 | Tasks |",
            "|---|---|---|---:|---:|---:|---:|---:|",
        ]
        for model, domains in sorted(models.items()):
            for domain, conditions in sorted(domains.items()):
                for condition, cell in sorted(conditions.items()):
                    pass_hat = cell.get("pass_hat") or {}
                    lines.append(
                        f"| {model} | {condition} | {domain} | "
                        f"{pass_hat.get('pass^1', '—')} | {pass_hat.get('pass^2', '—')} | "
                        f"{pass_hat.get('pass^3', '—')} | {pass_hat.get('pass^4', '—')} | "
                        f"{cell.get('n_tasks')} |"
                    )
        lines.append("")
    pilot_models = summary["pilot"]["models"]
    if pilot_models:
        lines += [
            "## Exploratory pilot (taskset v2.0 — not leaderboard rows)",
            "",
            "| Model | Cond | Domain | pass^1 | Trials | Tasks |",
            "|---|---|---|---:|---:|---:|",
        ]
        for model, domains in sorted(pilot_models.items()):
            for domain, conditions in sorted(domains.items()):
                for condition, cell in sorted(conditions.items()):
                    lines.append(
                        f"| {model} | {condition} | {domain} | "
                        f"{(cell.get('pass_hat') or {}).get('pass^1', '—')} | "
                        f"{cell.get('trials')} | {cell.get('n_tasks')} |"
                    )
        lines.append("")
    return "\n".join(lines) + "\n"


def write_checksums(out_dir: Path) -> Path:
    entries: list[str] = []
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file() or path.name == "CHECKSUMS.sha256":
            continue
        entries.append(f"{sha256_file_hex(path)}  {path.relative_to(out_dir)}")
    checksum_path = out_dir / "CHECKSUMS.sha256"
    checksum_path.write_text("\n".join(entries) + "\n", encoding="utf-8")
    return checksum_path


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--results", nargs="+", type=Path, default=[REPO_ROOT / "results"])
    parser.add_argument(
        "--pilot-results",
        nargs="+",
        type=Path,
        default=[REPO_ROOT / "results" / "ablation-normalized"],
    )
    parser.add_argument("--taskset-version", default="v5.0")
    parser.add_argument("--cmi-manifest", type=Path, default=CMI_MANIFEST_PATH)
    parser.add_argument("--leakage-report", type=Path, default=DEFAULT_LEAKAGE)
    parser.add_argument(
        "--models",
        default="",
        help="comma-separated expected models (default: models observed in results)",
    )
    parser.add_argument("--no-sync", action="store_true", help="skip LEADERBOARD.md sync")
    parser.add_argument(
        "--force-gated-sync",
        action="store_true",
        help="also overwrite paper/generated/ and hf/ (release-gated; off by default)",
    )
    args = parser.parse_args(argv)

    runs = load_unique_runs([*args.results, *args.pilot_results])
    verified_cells = build_cells(runs, args.taskset_version)
    pilot_cells = build_cells(runs, "v2.0")
    gate = run_gate(args.pilot_results[0] if args.pilot_results else None)
    leakage = load_json(args.leakage_report) if args.leakage_report.is_file() else None
    models_expected = (
        [name.strip() for name in args.models.split(",") if name.strip()]
        if args.models
        else list(DEFAULT_MODELS)
    )
    manifest = build_manifest(
        runs=runs,
        taskset_version=args.taskset_version,
        gate=gate,
        leakage_path=args.leakage_report,
        cmi_manifest_path=args.cmi_manifest,
        models_expected=models_expected,
    )
    summary = build_summary(
        verified_cells=verified_cells,
        pilot_cells=pilot_cells,
        gate=gate,
        models_expected=models_expected,
        leakage=leakage,
        taskset_version=args.taskset_version,
    )

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "manifest.json", manifest)
    write_json(out / "summary_metrics.json", summary)
    (out / "summary_metrics.csv").write_text(render_csv(summary), encoding="utf-8")
    (out / "paper_tables_v5.tex").write_text(render_paper_tables(summary), encoding="utf-8")
    (out / "macros_v5.tex").write_text(render_macros(summary), encoding="utf-8")
    (out / "hf_dataset_card_draft.md").write_text(
        render_hf_card_draft(manifest, summary), encoding="utf-8"
    )
    reproduce = out / "reproduce.sh"
    reproduce.write_text(render_reproduce(), encoding="utf-8")
    reproduce.chmod(reproduce.stat().st_mode | 0o111)

    sync_report: dict[str, Any] = {"generated_at": _now(), "written": [], "skipped": []}
    if not args.no_sync:
        leaderboard = REPO_ROOT / "results" / "LEADERBOARD.md"
        leaderboard.write_text(render_leaderboard(summary), encoding="utf-8")
        sync_report["written"].append(relpath(leaderboard))
        sync_report["skipped"].append(
            {
                "target": "paper/generated/tables.tex",
                "reason": "gated; paper tables are drafted in the bundle until v5.0.0 matrix is measured",
            }
        )
        sync_report["skipped"].append(
            {"target": "hf/README.md", "reason": "publishing gated by Issue #20"}
        )
    if args.force_gated_sync:
        (REPO_ROOT / "paper" / "generated").mkdir(parents=True, exist_ok=True)
        (REPO_ROOT / "paper" / "generated" / "tables_v5.tex").write_text(
            render_paper_tables(summary), encoding="utf-8"
        )
        (REPO_ROOT / "hf" / "dataset_card_v5_draft.md").write_text(
            render_hf_card_draft(manifest, summary), encoding="utf-8"
        )
        sync_report["written"].append("paper/generated/tables_v5.tex")
        sync_report["written"].append("hf/dataset_card_v5_draft.md")
    write_json(out / "sync_report.json", sync_report)

    checksums = write_checksums(out)
    print(
        json.dumps(
            {
                "status": summary["status"],
                "completed_cells": summary["matrix_expectation"]["completed_cells"],
                "expected_cells": summary["matrix_expectation"]["expected_cells"],
                "pilot_cells": sum(
                    len(conditions)
                    for domains in pilot_cells.values()
                    for conditions in domains.values()
                ),
                "gate_passed": gate.get("gate_passed"),
                "leakage_detected": (leakage or {}).get("leakage_detected"),
                "out": relpath(out),
            },
            indent=2,
        )
    )
    print(f"checksums: {relpath(checksums)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
