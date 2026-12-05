"""Paired cross-condition analysis (``banglatau compare``) and CSV summary export."""

from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from banglatau.metrics import (
    action_consistency,
    address_violation_breakdown,
    pass_hat_k,
)
from banglatau.paths import results_dir
from banglatau.scoring import is_quarantined_trial

__all__ = [
    "compare_results",
    "export_summary_csv",
    "paired_bootstrap_ci",
    "render_compare_markdown",
]

_COND_ORDER = ("C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9")


def _load_result_files(paths: Sequence[Path]) -> list[dict[str, Any]]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files.extend(
                sorted(
                    f
                    for f in p.glob("*.json")
                    if f.name not in {"leaderboard.json", "compare.json"}
                )
            )
        elif p.exists():
            files.append(p)
    out: list[dict[str, Any]] = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and "aggregate" in data and "tasks" in data:
            out.append(data)
    return out


def paired_bootstrap_ci(
    deltas: Sequence[float],
    *,
    n_resamples: int = 10_000,
    seed: int = 0,
) -> dict[str, float]:
    """Return mean delta and 95% paired bootstrap CI over tasks."""
    n = len(deltas)
    if n == 0:
        return {"delta": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    mean_d = sum(deltas) / n
    if n == 1:
        val = round(mean_d, 4)
        return {"delta": val, "ci_low": val, "ci_high": val}
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(n_resamples):
        sample_sum = sum(deltas[rng.randrange(n)] for _ in range(n))
        means.append(sample_sum / n)
    means.sort()
    lo_idx = int(0.025 * (n_resamples - 1))
    hi_idx = int(0.975 * (n_resamples - 1))
    return {
        "delta": round(mean_d, 4),
        "ci_low": round(means[lo_idx], 4),
        "ci_high": round(means[hi_idx], 4),
    }


def _task_passk_map(result: dict[str, Any], k: int = 1) -> dict[str, float]:
    out: dict[str, float] = {}
    for tid, trials in (result.get("tasks") or {}).items():
        clean = [t for t in trials if not is_quarantined_trial(t.get("failure_labels") or [])]
        if len(clean) >= k:
            rs = [int(t.get("reward", 0)) for t in clean]
            out[tid] = pass_hat_k(sum(rs), len(rs), k)
    return out


def _task_pass1_map(result: dict[str, Any]) -> dict[str, float]:
    return _task_passk_map(result, 1)


def _compare_pair(
    docs: list[dict[str, Any]],
    *,
    n_resamples: int,
    seed: int,
) -> dict[str, Any]:
    by_dom_cond: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for d in docs:
        cond = str(d.get("condition_id") or d.get("condition"))
        dom = str(d["domain"])
        by_dom_cond[dom][cond] = d

    per_domain: dict[str, Any] = {}
    overall_pass1_by_cond: dict[str, dict[str, float]] = defaultdict(dict)
    overall_fidelity: dict[str, list[dict[str, Any]]] = defaultdict(list)
    overall_failures: dict[str, Counter[str]] = defaultdict(Counter)
    overall_pass_hat: dict[str, list[dict[str, float]]] = defaultdict(list)

    for dom, cond_map in sorted(by_dom_cond.items()):
        dom_pass: dict[str, dict[str, float]] = {}
        dom_p1_maps: dict[str, dict[str, float]] = {}
        dom_fid: dict[str, dict[str, Any]] = {}
        dom_fail: dict[str, dict[str, int]] = {}
        for cond in _COND_ORDER:
            if cond not in cond_map:
                continue
            doc = cond_map[cond]
            agg = doc["aggregate"]
            dom_pass[cond] = dict(agg.get("pass_hat") or {})
            dom_fid[cond] = dict(agg.get("fidelity") or {})
            dom_fail[cond] = dict(agg.get("failures") or {})
            p1_map = _task_pass1_map(doc)
            dom_p1_maps[cond] = p1_map
            for tid, val in p1_map.items():
                overall_pass1_by_cond[cond][f"{dom}:{tid}"] = val
            overall_fidelity[cond].append(dom_fid[cond])
            overall_failures[cond].update(dom_fail[cond])
            overall_pass_hat[cond].append(dom_pass[cond])

        deltas: dict[str, Any] = {}
        if "C0" in dom_p1_maps:
            for cx in ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9"):
                if cx in dom_p1_maps:
                    shared = sorted(set(dom_p1_maps["C0"]) & set(dom_p1_maps[cx]))
                    diffs = [dom_p1_maps[cx][t] - dom_p1_maps["C0"][t] for t in shared]
                    deltas[f"{cx}_vs_C0"] = paired_bootstrap_ci(
                        diffs, n_resamples=n_resamples, seed=seed
                    )
        if "C1" in dom_p1_maps and "C3" in dom_p1_maps:
            shared = sorted(set(dom_p1_maps["C1"]) & set(dom_p1_maps["C3"]))
            diffs = [dom_p1_maps["C3"][t] - dom_p1_maps["C1"][t] for t in shared]
            deltas["C3_vs_C1"] = paired_bootstrap_ci(diffs, n_resamples=n_resamples, seed=seed)

        per_domain[dom] = {
            "pass_hat": dom_pass,
            "deltas": deltas,
            "fidelity": dom_fid,
            "failures": dom_fail,
        }

    overall_deltas: dict[str, Any] = {}
    if "C0" in overall_pass1_by_cond:
        for cx in ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9"):
            if cx in overall_pass1_by_cond:
                shared = sorted(set(overall_pass1_by_cond["C0"]) & set(overall_pass1_by_cond[cx]))
                diffs = [
                    overall_pass1_by_cond[cx][t] - overall_pass1_by_cond["C0"][t] for t in shared
                ]
                overall_deltas[f"{cx}_vs_C0"] = paired_bootstrap_ci(
                    diffs, n_resamples=n_resamples, seed=seed
                )
    if "C1" in overall_pass1_by_cond and "C3" in overall_pass1_by_cond:
        shared = sorted(set(overall_pass1_by_cond["C1"]) & set(overall_pass1_by_cond["C3"]))
        diffs = [overall_pass1_by_cond["C3"][t] - overall_pass1_by_cond["C1"][t] for t in shared]
        overall_deltas["C3_vs_C1"] = paired_bootstrap_ci(diffs, n_resamples=n_resamples, seed=seed)

    overall_p1 = {
        cond: round(sum(m.values()) / len(m), 4) for cond, m in overall_pass1_by_cond.items() if m
    }
    # Novel metrics: cross-condition action consistency with a paired
    # bootstrap CI over tasks, and address-form violations per condition/form.
    by_task: dict[str, dict[str, list[list[dict[str, Any]]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for doc in docs:
        condition = str(doc.get("condition_id") or doc.get("condition") or "")
        domain = str(doc.get("domain") or "")
        for task_id, trials in (doc.get("tasks") or {}).items():
            for trial in trials:
                detail = trial.get("detail") or {}
                specs = detail.get("tool_call_specs")
                calls = (
                    specs
                    if isinstance(specs, list) and specs
                    else [{"name": name, "args": {}} for name in (detail.get("tool_calls") or [])]
                )
                by_task[f"{domain}:{task_id}"][condition].append(calls)
    shares = [
        action_consistency(per_condition)["action_consistency"]
        for per_condition in by_task.values()
    ]
    action_report = {
        "action_consistency": round(sum(shares) / len(shares), 4) if shares else 0.0,
        "bootstrap_ci": paired_bootstrap_ci(shares, n_resamples=n_resamples, seed=seed),
        "n_tasks": len(shares),
    }
    return {
        "per_domain": per_domain,
        "overall": {
            "pass^1": overall_p1,
            "deltas": overall_deltas,
            "failures": {c: dict(cnt) for c, cnt in overall_failures.items()},
            "action_consistency": action_report,
            "address_violation": address_violation_breakdown(docs),
        },
    }


def compare_results(
    paths: Sequence[Path],
    *,
    n_resamples: int = 10_000,
    seed: int = 0,
) -> dict[str, Any]:
    """Run paired cross-condition comparison for each ``(agent_model, user_model)`` pair."""
    docs = _load_result_files(paths)
    by_pair: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for d in docs:
        by_pair[(str(d["agent_model"]), str(d["user_model"]))].append(d)

    pairs: list[dict[str, Any]] = []
    for (agent, user), pair_docs in sorted(by_pair.items()):
        comp = _compare_pair(pair_docs, n_resamples=n_resamples, seed=seed)
        pairs.append({"agent_model": agent, "user_model": user, **comp})
    return {"n_resamples": n_resamples, "seed": seed, "pairs": pairs}


def render_compare_markdown(report: dict[str, Any]) -> str:
    """Render ``compare_results()`` output as Markdown."""
    lines = ["# BanglaTau Paired Condition Comparison\n"]
    for pair in report.get("pairs", []):
        lines.append(f"## `{pair['agent_model']}` (user: `{pair['user_model']}`)\n")
        lines.append(
            "| Scope | C0 pass^1 | C1 pass^1 | C2 pass^1 | C3 pass^1 | C1−C0 (95% CI) | C2−C0 (95% CI) | C3−C0 (95% CI) | C3−C1 (95% CI) |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for dom, info in sorted(pair["per_domain"].items()):
            ph = info["pass_hat"]
            dl = info["deltas"]
            lines.append(
                "| {dom} | {c0} | {c1} | {c2} | {c3} | {d1} | {d2} | {d3} | {d31} |".format(
                    dom=dom,
                    c0=_fmt_p1(ph.get("C0", {}).get("pass^1")),
                    c1=_fmt_p1(ph.get("C1", {}).get("pass^1")),
                    c2=_fmt_p1(ph.get("C2", {}).get("pass^1")),
                    c3=_fmt_p1(ph.get("C3", {}).get("pass^1")),
                    d1=_fmt_ci(dl.get("C1_vs_C0")),
                    d2=_fmt_ci(dl.get("C2_vs_C0")),
                    d3=_fmt_ci(dl.get("C3_vs_C0")),
                    d31=_fmt_ci(dl.get("C3_vs_C1")),
                )
            )
        ov = pair["overall"]
        op = ov["pass^1"]
        od = ov["deltas"]
        lines.append(
            "| **overall** | {c0} | {c1} | {c2} | {c3} | {d1} | {d2} | {d3} | {d31} |".format(
                c0=_fmt_p1(op.get("C0")),
                c1=_fmt_p1(op.get("C1")),
                c2=_fmt_p1(op.get("C2")),
                c3=_fmt_p1(op.get("C3")),
                d1=_fmt_ci(od.get("C1_vs_C0")),
                d2=_fmt_ci(od.get("C2_vs_C0")),
                d3=_fmt_ci(od.get("C3_vs_C0")),
                d31=_fmt_ci(od.get("C3_vs_C1")),
            )
        )
        ac = ov.get("action_consistency") or {}
        av = ov.get("address_violation") or {}
        lines.append(
            f"- Action consistency (C0–C3): **{ac.get('action_consistency', 0.0):.3f}** "
            f"over {ac.get('n_tasks', 0)} tasks; paired bootstrap 95% CI "
            f"[{ac.get('bootstrap_ci', {}).get('ci_low', 0.0):+.3f}, "
            f"{ac.get('bootstrap_ci', {}).get('ci_high', 0.0):+.3f}]"
        )
        lines.append(
            f"- Address-form violation rate: **{av.get('overall', 0.0):.3f}**; "
            f"per condition {av.get('by_condition', {})}; "
            f"per form {av.get('by_address_form', {})}"
        )
        lines.append("")
    return "\n".join(lines)


def _fmt_p1(v: float | None) -> str:
    return f"{v:.3f}" if v is not None else "—"


def _fmt_ci(ci: dict[str, float] | None) -> str:
    if not ci:
        return "—"
    return f"{ci['delta']:+.3f} [{ci['ci_low']:+.3f}, {ci['ci_high']:+.3f}]"


_SUMMARY_FIELDS = [
    "agent_model",
    "user_model",
    "domain",
    "condition",
    "n_tasks",
    "trials",
    "pass^1",
    "pass^2",
    "pass^3",
    "pass^4",
    "mean_reward",
    "script_match",
    "address_form_match",
    "numeral_consistency",
    "simulator_compliance",
    "mean_runtime_cmi",
    "action_consistency",
    "address_violation_rate",
    "failures",
    "infra_retries",
    "infra_errors",
    "cost_usd",
    "taskset_version",
]


def _doc_action_consistency(doc: dict[str, Any]) -> float:
    """Within-document action consistency (modal sequence per task)."""
    condition = str(doc.get("condition_id") or doc.get("condition") or "")
    by_task: dict[str, list[list[dict[str, Any]]]] = defaultdict(list)
    for task_id, trials in (doc.get("tasks") or {}).items():
        for trial in trials:
            detail = trial.get("detail") or {}
            specs = detail.get("tool_call_specs")
            calls = (
                specs
                if isinstance(specs, list) and specs
                else [{"name": name, "args": {}} for name in (detail.get("tool_calls") or [])]
            )
            by_task[task_id].append(calls)
    values = [
        action_consistency({condition: seqs})["action_consistency"] for seqs in by_task.values()
    ]
    return round(sum(values) / len(values), 4) if values else 0.0


def export_summary_csv(paths: Sequence[Path], out_csv: Path | None = None) -> Path:
    """Export one summary CSV row per ``(agent, user, domain, condition)``."""
    docs = _load_result_files(paths)
    target = out_csv or (results_dir() / "summary.csv")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=_SUMMARY_FIELDS)
        writer.writeheader()
        for d in docs:
            agg = d.get("aggregate") or {}
            ph = agg.get("pass_hat") or {}
            fid = agg.get("fidelity") or {}
            writer.writerow(
                {
                    "agent_model": d.get("agent_model", ""),
                    "user_model": d.get("user_model", ""),
                    "domain": d.get("domain", ""),
                    "condition": d.get("condition_id") or d.get("condition", ""),
                    "n_tasks": agg.get("n_tasks", 0),
                    "trials": d.get("trials", agg.get("n_trials", 1)),
                    "pass^1": ph.get("pass^1", ""),
                    "pass^2": ph.get("pass^2", ""),
                    "pass^3": ph.get("pass^3", ""),
                    "pass^4": ph.get("pass^4", ""),
                    "mean_reward": agg.get("mean_reward", ""),
                    "script_match": fid.get("script_match", ""),
                    "address_form_match": fid.get("address_form_match", ""),
                    "numeral_consistency": fid.get("numeral_consistency", ""),
                    "simulator_compliance": d.get(
                        "simulator_compliance", agg.get("simulator_compliance", "")
                    ),
                    "mean_runtime_cmi": d.get("mean_runtime_cmi", agg.get("mean_runtime_cmi", "")),
                    "action_consistency": _doc_action_consistency(d),
                    "address_violation_rate": address_violation_breakdown([d])["overall"],
                    "failures": json.dumps(agg.get("failures") or {}, ensure_ascii=False),
                    "infra_retries": d.get("infra_retries", d.get("rate_limit_429_count", 0)),
                    "infra_errors": d.get("infra_errors", d.get("infra_error_count", 0)),
                    "cost_usd": d.get("cost_usd", 0.0),
                    "taskset_version": d.get("taskset_version", ""),
                }
            )
    return target
