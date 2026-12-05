#!/usr/bin/env python3
"""Build the synchronized, reproducible v5.0.0 baseline release bundle.

Every number written here is derived from saved raw run artifacts. Missing
domains/conditions/models are labelled ``Unmeasured / Pending`` — never filled
in, estimated or hand-typed. CMI-dependent fidelity metrics are marked
``Provisional (Pending CMI Freeze)`` until the manifest verifies against the
current gold file.

    uv run python scripts/build_baseline_release.py \
        --runs-dir results/runs/baseline_v5 \
        --out-dir results/releases/v5.0.0-baseline
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import shutil
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from banglatau.metrics import pass_hat_k
from banglatau.scoring import SCORING_VERSION

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs" / "baseline_v5.json"
DEFAULT_GOLD = ROOT / "tests" / "data" / "cmi_gold.jsonl"
DEFAULT_MANIFEST = ROOT / "tests" / "data" / "cmi_gold.manifest.json"
UNMEASURED = "Unmeasured / Pending"
PROVISIONAL = "Provisional (Pending CMI Freeze)"
BUCKETS = ("pass", "task_failure", "fidelity_failure", "infra_error")
FIELDS = (
    "model_tier",
    "model_id",
    "domains",
    "conditions",
    "trials_per_task",
    "n_tasks",
    "n_episodes",
    "pass@1",
    "pass^1",
    "pass^2",
    "pass^3",
    "pass^4",
    "task_failure",
    "fidelity_failure",
    "infra_error",
    "tokens_in",
    "tokens_out",
    "cost_usd",
    "runtime_s",
)


def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def verify_pins(config: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for field in ("taskset_files_sha256", "scorer_files_sha256"):
        for rel, expected in config.get(field, {}).items():
            path = ROOT / rel
            if not path.exists():
                problems.append(f"missing pinned file: {rel}")
            elif sha256(path) != expected:
                problems.append(f"hash drift: {rel}")
    return problems


def cmi_state() -> dict[str, Any]:
    if not DEFAULT_MANIFEST.exists():
        return {"frozen": False, "label": PROVISIONAL, "reason": "manifest missing"}
    manifest = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
    current = sha256(DEFAULT_GOLD)
    ok = bool(manifest.get("frozen")) and manifest.get("source_sha256") == current
    return {
        "frozen": ok,
        "label": "Verified (CMI frozen)" if ok else PROVISIONAL,
        "reason": "manifest verified" if ok else "manifest sha256 does not match current gold",
        "manifest_sha256": sha256(DEFAULT_MANIFEST),
        "source_sha256": current,
    }


def _load_results(runs_dir: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for path in sorted(runs_dir.glob("**/*.json")):
        if path.name in {"index.json", "summary.json", "manifest.json"}:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or "aggregate" not in data or "tasks" not in data:
            continue
        if data.get("dry_run"):  # mock agents are never leaderboard evidence
            continue
        tier = path.parent.name if path.parent != runs_dir else "unassigned"
        out.append({"path": path, "tier": tier, "data": data})
    return out


def _cell_pass_rates(data: dict[str, Any]) -> dict[int, list[float]]:
    """Unbiased pass^k per task within this one (domain, condition) cell."""
    rates: dict[int, list[float]] = defaultdict(list)
    for rewards in data["tasks"].values():
        vals = [int(t["reward"]) for t in rewards]
        n = len(vals)
        if not n:
            continue
        successes = sum(vals)
        for k in (1, 2, 3, 4):
            if k <= n:
                rates[k].append(pass_hat_k(successes, n, k))
    return rates


def summarize(entries: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any]:
    by_tier: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in entries:
        by_tier[entry["tier"]].append(entry)

    models: dict[str, dict[str, Any]] = {}
    for tier, group in sorted(by_tier.items()):
        model_ids = sorted({e["data"].get("agent_model", "unknown") for e in group})
        user_ids = sorted({e["data"].get("user_model", "unknown") for e in group})
        k_rates: dict[int, list[float]] = defaultdict(list)
        buckets = dict.fromkeys(BUCKETS, 0)
        tokens_in = tokens_out = episodes = 0
        cost = runtime = 0.0
        domains: set[str] = set()
        conditions: set[str] = set()
        n_tasks = 0
        trials: set[int] = set()
        for e in group:
            data = e["data"]
            domains.add(str(data.get("domain", "?")))
            conditions.add(str(data.get("condition", "?")))
            n_tasks += int(data["aggregate"].get("n_tasks", 0))
            trials.add(int(data.get("trials", 0)))
            episodes += len(data.get("tasks", {})) * int(data.get("trials", 0))
            for k, values in _cell_pass_rates(data).items():
                k_rates[k].extend(values)
            tele = data.get("telemetry") or {}
            tokens_in += int(tele.get("tokens_in", 0))
            tokens_out += int(tele.get("tokens_out", 0))
            cost += float(tele.get("cost_usd", 0.0))
            runtime += float(tele.get("latency_s", 0.0))
            for b, count in (data.get("outcome_buckets") or {}).items():
                if b in buckets:
                    buckets[b] += int(count)
        rewards = [
            int(t["reward"])
            for e in group
            for trials_list in e["data"]["tasks"].values()
            for t in trials_list
        ]
        models[tier] = {
            "model_tier": tier,
            "model_ids": model_ids,
            "reference_user_ids": user_ids,
            "domains": sorted(domains),
            "conditions": sorted(conditions),
            "trials_per_task": sorted(trials),
            "n_tasks": n_tasks,
            "n_episodes": episodes,
            "pass_at_1": round(sum(rewards) / len(rewards), 6) if rewards else None,
            **{
                f"pass^{k}": round(sum(v) / len(v), 6) if v else None
                for k, v in sorted(k_rates.items())
            },
            "failure_splits": buckets,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost_usd": round(cost, 6),
            "runtime_s": round(runtime, 6),
        }

    all_domains = sorted({d for e in entries for d in [e["data"].get("domain")] if d})
    all_conditions = config.get("conditions", [])
    matrix: dict[str, dict[str, dict[str, str]]] = {}
    for tier, entry_group in sorted(by_tier.items()):
        matrix[tier] = {}
        for domain in all_domains or ["bank", "fcommerce", "mfs", "telecom"]:
            matrix[tier][domain] = {}
            for condition in all_conditions:
                present = any(
                    e["data"].get("domain") == domain
                    and e["data"].get("condition") == condition
                    for e in entry_group
                )
                matrix[tier][domain][condition] = "Measured" if present else UNMEASURED

    return {
        "schema": "banglatau.baseline_summary/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "benchmark_version": config.get("benchmark_version"),
        "taskset_version": config.get("taskset_version"),
        "scorer_version": SCORING_VERSION,
        "reference_user_spec": config.get("reference_user_spec"),
        "conditions": all_conditions,
        "trials_per_task": config.get("trials_per_task"),
        "pin_drift": verify_pins(config),
        "cmi": cmi_state(),
        "models": models,
        "matrix": matrix,
    }


def _fmt(value: Any) -> str:
    if value is None:
        return UNMEASURED
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def render_markdown(summary: dict[str, Any]) -> str:
    cfg_note = summary["pin_drift"] or ["none"]
    lines = [
        "# BanglaTau v5.0.0 — first real-model baseline",
        "",
        "Generated from saved raw trajectories by `scripts/build_baseline_release.py`. "
        "No hand-entered scores. Mock/dry runs are excluded.",
        "",
        f"- Benchmark: `{summary['benchmark_version']}` · taskset `{summary['taskset_version']}` "
        f"· scorer `{summary['scorer_version']}` · conditions `{', '.join(summary['conditions'])}` "
        f"· trials/task `{summary['trials_per_task']}`",
        f"- Reference user: `{summary['reference_user_spec']}`",
        f"- Pin drift: {', '.join(cfg_note)}",
        f"- CMI language fidelity: **{summary['cmi']['label']}** "
        f"({summary['cmi']['reason']})",
        "",
        "## Measured models",
        "",
        "| Tier | Model ID(s) | pass@1 | pass^1 | pass^2 | pass^3 | pass^4 | "
        "task_failure | fidelity_failure | infra_error | tokens_in | tokens_out | "
        "cost_usd | runtime_s |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tier, m in summary["models"].items():
        cells = [
            tier,
            ", ".join(f"`{x}`" for x in m["model_ids"]),
            _fmt(m.get("pass_at_1")),
            *[_fmt(m.get(f"pass^{k}")) for k in (1, 2, 3, 4)],
            str(m["failure_splits"]["task_failure"]),
            str(m["failure_splits"]["fidelity_failure"]),
            str(m["failure_splits"]["infra_error"]),
            str(m["tokens_in"]),
            str(m["tokens_out"]),
            f"${m['cost_usd']:.6f}",
            f"{m['runtime_s']:.2f}",
        ]
        lines.append("| " + " | ".join(cells) + " |")
    if not summary["models"]:
        lines.append("| " + " | ".join(["—"] * 14) + " |")
    lines += [
        "",
        "## Coverage matrix",
        "",
        "| Tier | Domain | " + " | ".join(summary["conditions"]) + " |",
        "|---|---|" + "---|" * len(summary["conditions"]),
    ]
    for tier, domains in summary["matrix"].items():
        for domain, conditions in domains.items():
            lines.append(
                f"| {tier} | {domain} | "
                + " | ".join(conditions.get(c, UNMEASURED) for c in summary["conditions"])
                + " |"
            )
    lines += [
        "",
        "## Unmeasured / Deferred Scope",
        "",
        "- Any cell above marked `Unmeasured / Pending` has **no** saved raw artifact; "
        "no score is inferred from another model, tier, domain or condition.",
        "- Web leaderboard UI redesign, new task categories/conditions and "
        "`BanglaTau-Train` fine-tuning are **deferred** under this release's scope lock.",
        "- CMI-dependent language-fidelity metrics are provisional until "
        "`tests/data/cmi_gold.manifest.json` is verified against the current gold file.",
        "",
    ]
    return "\n".join(lines)


def write_csv(summary: dict[str, Any], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for tier, m in summary["models"].items():
            writer.writerow(
                [
                    tier,
                    ";".join(m["model_ids"]),
                    ";".join(m["domains"]),
                    ";".join(m["conditions"]),
                    ";".join(map(str, m["trials_per_task"])),
                    m["n_tasks"],
                    m["n_episodes"],
                    m.get("pass_at_1"),
                    *[m.get(f"pass^{k}") for k in (1, 2, 3, 4)],
                    m["failure_splits"]["task_failure"],
                    m["failure_splits"]["fidelity_failure"],
                    m["failure_splits"]["infra_error"],
                    m["tokens_in"],
                    m["tokens_out"],
                    m["cost_usd"],
                    m["runtime_s"],
                ]
            )


def compress_trajectories(entries: list[dict[str, Any]], out_dir: Path) -> list[dict[str, Any]]:
    index: list[dict[str, Any]] = []
    for e in entries:
        jsonl = e["path"].with_suffix(".jsonl")
        if not jsonl.exists():
            continue
        data = e["data"]
        rel = Path(e["tier"]) / str(data.get("domain")) / f"{data.get('condition')}.jsonl.gz"
        dest = out_dir / "raw_trajectories" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        with jsonl.open("rb") as src, gzip.open(dest, "wb") as gz:
            shutil.copyfileobj(src, gz)
        for line in jsonl.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            index.append(
                {
                    "tier": e["tier"],
                    "domain": data.get("domain"),
                    "condition": data.get("condition"),
                    "trial": record.get("trial"),
                    "task_id": record.get("task_id"),
                    "outcome_bucket": record.get("outcome_bucket"),
                    "sha256": "sha256:" + hashlib.sha256(line.encode()).hexdigest(),
                    "archive": str(rel),
                }
            )
    return index


REPRODUCE = """#!/usr/bin/env bash
# BanglaTau v5.0.0 baseline — exact verification commands (offline by default).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# 1. Verify pinned taskset / scorer / manifest checksums.
uv run python scripts/build_baseline_release.py --verify-pins-only

# 2. Replay the deterministic oracle (no model calls).
uv run banglatau oracle --all

# 3. Re-score every saved raw trajectory offline (no model calls).
uv run banglatau rescore results/releases/v5.0.0-baseline/raw_trajectories

# 4. Rebuild the summary and leaderboard from the raw artifacts.
uv run python scripts/build_baseline_release.py \\
  --runs-dir results/runs/baseline_v5 \\
  --out-dir results/releases/v5.0.0-baseline

# 5. Reproduce ONE model run from scratch (set MODEL_ID / USER_ID first).
# BANGLATAU_BUDGET_USD=<cap> uv run banglatau run-suite \\
#   --agent "$MODEL_ID" --user "$USER_ID" --trials 4 \\
#   --domains mfs,fcommerce,bank,telecom --conditions C0,C1,C2,C3 \\
#   --out-dir results/runs/baseline_v5/<tier> \\
#   --trajectory-dir results/runs/baseline_v5/<tier>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", default="results/runs/baseline_v5")
    parser.add_argument("--out-dir", default="results/releases/v5.0.0-baseline")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--verify-pins-only", action="store_true")
    args = parser.parse_args()

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    problems = verify_pins(config)
    if args.verify_pins_only:
        print(json.dumps({"ok": not problems, "problems": problems}, indent=2))
        return 0 if not problems else 1
    if problems:
        print("pin drift detected; refusing to build:", file=sys.stderr)
        for p in problems:
            print(" -", p, file=sys.stderr)
        return 1

    runs_dir = ROOT / args.runs_dir if not Path(args.runs_dir).is_absolute() else Path(args.runs_dir)
    out_dir = ROOT / args.out_dir if not Path(args.out_dir).is_absolute() else Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = _load_results(runs_dir)
    summary = summarize(entries, config)
    (out_dir / "baseline_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    write_csv(summary, out_dir / "baseline_summary.csv")
    markdown = render_markdown(summary)
    (out_dir / "LEADERBOARD.md").write_text(markdown, encoding="utf-8")
    (ROOT / "results" / "LEADERBOARD.md").write_text(markdown, encoding="utf-8")
    index = compress_trajectories(entries, out_dir)
    (out_dir / "raw_trajectories" / "index.jsonl").write_text(
        "\n".join(json.dumps(i, ensure_ascii=False, sort_keys=True) for i in index)
        + ("\n" if index else ""),
        encoding="utf-8",
    )
    reproduce = out_dir / "reproduce.sh"
    reproduce.write_text(REPRODUCE, encoding="utf-8")
    reproduce.chmod(0o755)
    print(json.dumps({
        "out_dir": str(out_dir),
        "n_runs": len(entries),
        "n_trajectory_records": len(index),
        "models": sorted(summary["models"]),
        "cmi": summary["cmi"]["label"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
