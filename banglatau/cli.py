"""Command-line interface: ``banglatau <command>``.

Commands
--------
``oracle``       replay every task's golden actions and verify the DB hash
``run``          run an experiment (mock by default; any LiteLLM model id works)
``score``        summarise a result file
``leaderboard``  build/show the Markdown leaderboard from real run files
``conditions``   print the C0–C3 condition matrix
``tasks``        count/list tasks per domain
``export-hf``    write a Hugging Face ``datasets``-compatible JSONL export

Everything is offline by default: ``run`` uses ``mock/perfect`` and
``mock/user``, so CI and demos never touch a paid API.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from banglatau import __version__
from banglatau.cmi import CMIStats, compute_cmi, load_cmi_config
from banglatau.compare import (
    compare_results,
    export_summary_csv,
    render_compare_markdown,
)
from banglatau.conditions import conditions_as_json
from banglatau.domains import list_all_domains, list_domains, load_domain
from banglatau.leaderboard import build_leaderboard, render_markdown, write_leaderboard
from banglatau.mcp_server import serve_stdio
from banglatau.metrics.stats import ablation_mcnemar_report
from banglatau.oracle import run_oracle, run_oracle_all, summarize
from banglatau.paths import results_dir
from banglatau.runner import RunConfig, run_experiment, run_suite, summarize_result
from banglatau.schema import load_tasks
from banglatau.tasksets import load_manifest, verify_taskset
from banglatau.webexport import LOCAL_OLLAMA_MODELS, collect_results, export_submission

__all__ = ["build_parser", "main"]


def _print_json(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------


def _domains_root(root: str | None) -> Path | None:
    """Resolve ``--root`` to a directory of domain folders.

    ``--root train`` points at the train project root (which holds
    ``train/domains/``); a direct domains directory also works.  ``None`` keeps
    the frozen benchmark behaviour exactly as before.
    """
    if root is None:
        return None
    path = Path(root).expanduser().resolve()
    if (path / "domains").is_dir():
        return path / "domains"
    return path


def cmd_oracle(args: argparse.Namespace) -> int:
    root = _domains_root(getattr(args, "root", None))
    if args.all or not args.domain:
        report = run_oracle_all(root=root)
        summary = summarize(report)
        _print_json(summary)
        return 0 if summary["ok"] else 1
    try:
        results = run_oracle(args.domain, root=root)
    except KeyError as exc:
        _print_json({"error": str(exc)})
        return 1
    failed = [r.as_dict() for r in results if not r.ok]
    summary = {
        "domain": args.domain,
        "total": len(results),
        "failed": len(failed),
        "failures": failed,
        "ok": not failed,
    }
    _print_json(summary)
    return 0 if not failed else 1


def cmd_run(args: argparse.Namespace) -> int:
    out = Path(args.out) if args.out else _default_out_path(args)
    config = RunConfig(
        domain=args.domain,
        condition=args.condition,
        agent=args.agent,
        user=args.user,
        trials=args.trials,
        seed=args.seed,
        max_steps=args.max_steps,
        budget_usd=args.budget,
        dry_run=args.dry_run,
        limit=args.limit,
        max_total_wait_s=args.max_wait,
        normalize_banglish=bool(getattr(args, "pre_normalize", False)),
        perturb_seed=getattr(args, "perturb_seed", None),
    )
    result = run_experiment(config, out=out)
    summary = summarize_result(result)
    summary["result_file"] = str(out)
    _print_json(summary)
    return 0


def _default_out_path(args: argparse.Namespace) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_agent = args.agent.replace("/", "-").replace(":", "-")
    seed = getattr(args, "perturb_seed", None)
    suffix = f"_p{seed}" if seed is not None else ""
    return results_dir() / f"{stamp}_{args.domain}_{args.condition}_{safe_agent}{suffix}.json"


def cmd_score(args: argparse.Namespace) -> int:
    path = Path(args.result)
    if not path.exists():
        print(f"error: no such result file: {path}", file=sys.stderr)
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"error: invalid result file {path}: {exc}", file=sys.stderr)
        return 2
    if not isinstance(data, dict):
        print(f"error: result file {path} must contain a JSON object", file=sys.stderr)
        return 2
    summary = summarize_result(data)
    if args.per_task:
        summary["tasks"] = data.get("tasks", {})
    _print_json(summary)
    return 0


def cmd_leaderboard(args: argparse.Namespace) -> int:
    if args.action == "build":
        entries = build_leaderboard()
        path = write_leaderboard()
        _print_json({"entries": len(entries), "markdown": str(path)})
        return 0
    print(render_markdown())
    return 0


def cmd_conditions(args: argparse.Namespace) -> int:
    print(conditions_as_json(include_v3=bool(getattr(args, "all", False))))
    return 0


def cmd_tasks(args: argparse.Namespace) -> int:
    names = [args.domain] if args.domain else list_all_domains()
    payload: dict[str, Any] = {}
    for name in names:
        tasks = load_tasks(name)
        by_difficulty: dict[str, int] = {}
        for task in tasks:
            by_difficulty[task.difficulty] = by_difficulty.get(task.difficulty, 0) + 1
        payload[name] = {
            "total": len(tasks),
            "by_difficulty": by_difficulty,
            "ids": [t.id for t in tasks] if args.ids else None,
        }
    _print_json(payload)
    return 0


def cmd_inventory(args: argparse.Namespace) -> int:
    """Print deterministic dataset counts for the whole benchmark."""
    names = [args.domain] if args.domain else list_domains()
    payload: dict[str, Any] = {}
    for name in names:
        domain = load_domain(name)
        db_records = {
            key: len(value) for key, value in domain.db.items() if isinstance(value, list | dict)
        }
        payload[name] = {
            "tasks": len(domain.tasks),
            "read_tools": len(domain.read_tools),
            "write_tools": len(domain.write_tools),
            "db_records": db_records,
            "policy_chars": {"en": len(domain.policy_en), "bn": len(domain.policy_bn)},
            "by_script": dict(sorted(Counter(t.user.script for t in domain.tasks).items())),
            "by_difficulty": dict(sorted(Counter(t.difficulty for t in domain.tasks).items())),
        }
    _print_json(payload)
    return 0


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * p
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _resolve_dotted_field(obj: Any, dotted: str) -> str:
    cur = obj
    for part in dotted.split("."):
        cur = cur[part] if isinstance(cur, dict) else getattr(cur, part)
    return str(cur)


def _cmi_summary_row(label: str, stats_list: list[CMIStats]) -> dict[str, Any]:
    cmis = sorted(float(s.cmi) for s in stats_list)
    switches = [int(s.switch_points) for s in stats_list]
    total_toks = sum(int(s.n_tokens) for s in stats_list)
    total_unk = sum(int(s.n_unknown) for s in stats_list)
    total_amb = sum(int(s.n_ambiguous) for s in stats_list)
    n = len(stats_list)
    return {
        "group": label,
        "n": n,
        "mean_cmi": round(sum(cmis) / n, 2) if n else 0.0,
        "median_cmi": round(_percentile(cmis, 0.50), 2),
        "p90_cmi": round(_percentile(cmis, 0.90), 2),
        "mean_switch_points": round(sum(switches) / n, 2) if n else 0.0,
        "unk_rate": round(total_unk / total_toks, 4) if total_toks else 0.0,
        "ambig_rate": round(total_amb / total_toks, 4) if total_toks else 0.0,
    }


def cmd_cmi(args: argparse.Namespace) -> int:
    names = [args.domain] if args.domain else list_domains()
    cfg = load_cmi_config()
    field = args.field or cfg.default_field

    all_stats: list[CMIStats] = []
    by_domain_script: list[dict[str, Any]] = []
    for name in names:
        tasks = load_tasks(name)
        task_stats = [compute_cmi(_resolve_dotted_field(t, field), field=field) for t in tasks]
        all_stats.extend(task_stats)
        for script in ("bangla", "mixed"):
            subset = [s for t, s in zip(tasks, task_stats, strict=True) if t.user.script == script]
            if subset:
                by_domain_script.append(_cmi_summary_row(f"{name}/{script}", subset))

    overall = _cmi_summary_row("overall", all_stats)
    if args.report:
        print(
            f"{'Group':<20} {'N':>4} {'Mean':>6} {'Med':>6} {'P90':>6} {'SwPt':>6} {'Unk%':>7} {'Amb%':>7}"
        )
        print("-" * 68)
        for row in [*by_domain_script, overall]:
            print(
                f"{row['group']:<20} {row['n']:>4} {row['mean_cmi']:>6.2f} "
                f"{row['median_cmi']:>6.2f} {row['p90_cmi']:>6.2f} "
                f"{row['mean_switch_points']:>6.2f} {row['unk_rate']*100:>6.2f}% "
                f"{row['ambig_rate']*100:>6.2f}%"
            )
        return 0

    _print_json({"field": field, "rows": by_domain_script, "overall": overall})
    return 0


def cmd_verify_taskset(args: argparse.Namespace) -> int:
    result = verify_taskset(args.taskset_version)
    _print_json(result)
    return 0 if result["ok"] else 1


def cmd_run_suite(args: argparse.Namespace) -> int:
    dom_list = (
        list_all_domains()
        if args.domains == "all"
        else [d.strip() for d in args.domains.split(",") if d.strip()]
    )
    cond_list = [c.strip() for c in args.conditions.split(",") if c.strip()]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.out_dir) if args.out_dir else (results_dir() / stamp)
    cache_dir = Path(args.cache_dir) if args.cache_dir else None

    total_tasks = sum(
        min(len(load_tasks(d)), args.limit) if args.limit is not None else len(load_tasks(d))
        for d in dom_list
    )
    plan = {
        "cells": len(dom_list) * len(cond_list),
        "domains": dom_list,
        "conditions": cond_list,
        "tasks": total_tasks,
        "trials": args.trials,
        "total_episodes": total_tasks * len(cond_list) * args.trials,
        "out_dir": str(out_dir),
        "perturb_seed": getattr(args, "perturb_seed", None),
    }
    print(json.dumps({"plan": plan}, ensure_ascii=False))
    summary = run_suite(
        agent=args.agent,
        user=args.user,
        trials=args.trials,
        domains=dom_list,
        conditions=cond_list,
        budget_usd=args.budget,
        out_dir=out_dir,
        cache_dir=cache_dir,
        max_steps=args.max_steps,
        seed=args.seed,
        dry_run=args.dry_run,
        limit=args.limit,
        max_total_wait_s=args.max_wait,
        normalize_banglish=bool(getattr(args, "pre_normalize", False)),
        perturb_seed=getattr(args, "perturb_seed", None),
    )
    _print_json(summary)
    return 1 if summary["aborted_on_budget"] else 0


def cmd_compare(args: argparse.Namespace) -> int:
    paths = [Path(p) for p in args.paths] if args.paths else [results_dir()]
    report = compare_results(paths, n_resamples=args.resamples, seed=args.seed)
    out_json = Path(args.out) if args.out else (results_dir() / "compare.json")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(render_compare_markdown(report))
    return 0


def cmd_export_summary(args: argparse.Namespace) -> int:
    paths = [Path(p) for p in args.paths] if args.paths else [results_dir()]
    out_csv = Path(args.out) if args.out else (results_dir() / "summary.csv")
    written = export_summary_csv(paths, out_csv=out_csv)
    _print_json({"summary_csv": str(written)})
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    if getattr(args, "action", "serve") == "serve":
        return serve_stdio(default_pre_normalize=bool(getattr(args, "pre_normalize", False)))
    return 2


def cmd_stats(args: argparse.Namespace) -> int:
    base_paths = [Path(p) for p in (args.baseline or [results_dir()])]
    treat_paths = [Path(p) for p in (args.normalized or [results_dir() / "ablation-normalized"])]
    base_docs = [
        d for d in collect_results(base_paths) if not bool(d.get("normalize_banglish", False))
    ]
    treat_docs = [
        d for d in collect_results(treat_paths) if bool(d.get("normalize_banglish", False))
    ]
    if not treat_docs and args.normalized:
        treat_docs = collect_results(treat_paths)
    report = ablation_mcnemar_report(
        base_docs, treat_docs, n_resamples=args.resamples, seed=args.seed
    )
    _print_json(report)
    return 0


def cmd_export_submission(args: argparse.Namespace) -> int:
    paths = [Path(p) for p in args.paths] if args.paths else [results_dir()]
    out_path = Path(args.out) if args.out else None
    models = tuple(args.models.split(",")) if args.models else LOCAL_OLLAMA_MODELS
    written = export_submission(
        paths=paths,
        out=out_path,
        models_filter=models,
        include_all_models=bool(args.all_models),
    )
    bundle = json.loads(written.read_text(encoding="utf-8"))
    _print_json(
        {
            "out": str(written),
            "models": len(bundle.get("models") or []),
            "trajectories": len(bundle.get("trajectories") or []),
            "bundle_sha256": (bundle.get("signature") or {}).get("bundle_sha256"),
        }
    )
    return 0


def cmd_export_hf(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    data_file = out / "tasks.jsonl"
    total = 0
    with data_file.open("w", encoding="utf-8") as fh:
        for name in list_domains():
            for task in load_tasks(name):
                row = {
                    "task_id": task.id,
                    "domain": task.domain,
                    "user_persona": task.user.persona,
                    "user_address_form": task.user.address_form,
                    "user_script": task.user.script,
                    "user_noise": task.user.noise,
                    "instructions": task.user.instructions,
                    "known_info": json.dumps(task.user.known_info, ensure_ascii=False),
                    "expected_actions": json.dumps(
                        [a.model_dump() for a in task.expected_actions], ensure_ascii=False
                    ),
                    "required_outputs": json.dumps(task.required_outputs, ensure_ascii=False),
                    "forbidden_actions": json.dumps(task.forbidden_actions, ensure_ascii=False),
                    "final_db_hash": task.final_db_hash,
                    "difficulty": task.difficulty,
                }
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                total += 1
    (out / "README.md").write_text(_hf_card(total), encoding="utf-8")
    manifest = load_manifest("v1.0")
    if total != manifest["total_tasks"]:
        raise ValueError(
            f"export-hf row count {total} does not match v1.0 manifest {manifest['total_tasks']}"
        )
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    _print_json({"out": str(out), "rows": total, "taskset_version": manifest["version"]})
    return 0


def _hf_card(total: int) -> str:
    return (
        "---\n"
        "license: mit\n"
        "language:\n- bn\n- en\n"
        "task_categories:\n- text-generation\n"
        "tags:\n- benchmark\n- tool-calling\n- bangla\n- banglish\n"
        "---\n\n"
        "# BanglaTau\n\n"
        f"{total} executable customer-service tasks for Bangla/Banglish tool-calling agents.\n"
        "Each row carries the user's private goal, the golden tool calls, required\n"
        "outputs and the final database hash. All brands, people and accounts are\n"
        "fictional. Generated by `banglatau export-hf`.\n\n"
        "The canonical repository is https://github.com/nurunnobejisan/BanglaTau.\n"
    )


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------


def _add_run_arguments(p: argparse.ArgumentParser) -> None:
    """Shared arguments for ``run`` and its ``eval`` alias."""
    p.add_argument("--domain", required=True, choices=list_all_domains())
    p.add_argument(
        "--condition",
        default="C2",
        help="C0..C11 or alias (en, bn-user, banglish-user, bn-full, asr, dialect, injection, persist)",
    )
    p.add_argument("--agent", default="mock/perfect", help="mock/perfect or a LiteLLM model id")
    p.add_argument("--user", default="mock/user", help="mock/user or a LiteLLM model id")
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--max-steps", type=int, default=30)
    p.add_argument("--budget", type=float, default=5.0, help="USD budget guard")
    p.add_argument("--dry-run", action="store_true", help="mark results as a dry run")
    p.add_argument(
        "--pre-normalize",
        "--normalize-banglish",
        dest="pre_normalize",
        action="store_true",
        help="pre-normalize Banglish user turns with banglish-normalizer before agent sees them (aliases: --pre-normalize, --normalize-banglish)",
    )
    p.add_argument("--limit", type=int, default=None, help="limit to first N tasks")
    p.add_argument(
        "--max-wait",
        type=float,
        default=None,
        help="max total 429 retry wait seconds (default: 300 or BANGLATAU_MAX_WAIT_S)",
    )
    p.add_argument(
        "--perturb-seed",
        type=int,
        default=None,
        help="deterministically perturb names, phones, BDT amounts, dates and ids",
    )
    p.add_argument("--out", help="result JSON path")




def cmd_init_domain(args: argparse.Namespace) -> int:
    from banglatau.scaffold import init_domain

    target = init_domain(
        args.name,
        Path(args.openapi),
        Path(args.out) if args.out else None,
        root=Path.cwd(),
    )
    _print_json({"ok": True, "domain": args.name, "path": str(target)})
    return 0

def cmd_export_web(args: argparse.Namespace) -> int:
    from banglatau.webexport import export_web

    target = export_web(
        paths=[Path(p) for p in args.paths] if args.paths else None,
        out=Path(args.out) if args.out else None,
    )
    _print_json({"out": str(target)})
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="banglatau",
        description="BanglaTau: a Tool-Agent-User benchmark for Bangla and Banglish agents.",
    )
    parser.add_argument("--version", action="version", version=f"banglatau {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_id = sub.add_parser("init-domain", help="scaffold a new executable domain from an OpenAPI JSON spec")
    p_id.add_argument("--name", required=True, help="new domain name")
    p_id.add_argument("--openapi", required=True, help="path to OpenAPI 3.x JSON spec")
    p_id.add_argument("--out", help="output directory (default domains/<name>)")
    p_id.set_defaults(func=cmd_init_domain)

    p_oracle = sub.add_parser("oracle", help="replay golden actions and verify DB hashes")
    p_oracle.add_argument("--domain", help="one domain (default: all)")
    p_oracle.add_argument("--all", action="store_true", help="run every domain (default)")
    p_oracle.add_argument(
        "--root",
        help="alternate domains root (e.g. 'train' for BanglaTau-Train); "
        "omitted means the frozen v1.0 benchmark",
    )
    p_oracle.set_defaults(func=cmd_oracle)

    p_run = sub.add_parser("run", help="run an experiment")
    _add_run_arguments(p_run)
    p_run.set_defaults(func=cmd_run)

    p_eval = sub.add_parser("eval", help="alias for run (v4.5+ evaluation entry point)")
    _add_run_arguments(p_eval)
    p_eval.set_defaults(func=cmd_run)

    p_score = sub.add_parser("score", help="summarise a result file")
    p_score.add_argument("result")
    p_score.add_argument("--per-task", action="store_true")
    p_score.set_defaults(func=cmd_score)

    p_lb = sub.add_parser("leaderboard", help="build or show the leaderboard")
    p_lb.add_argument("action", choices=["build", "show"], nargs="?", default="show")
    p_lb.set_defaults(func=cmd_leaderboard)

    p_cond = sub.add_parser("conditions", help="print the condition matrix")
    p_cond.add_argument("--all", action="store_true", help="include v3.0 C4-C8 conditions")
    p_cond.set_defaults(func=cmd_conditions)

    p_tasks = sub.add_parser("tasks", help="count tasks per domain")
    p_tasks.add_argument("--domain")
    p_tasks.add_argument("--ids", action="store_true")
    p_tasks.set_defaults(func=cmd_tasks)

    p_hf = sub.add_parser("export-hf", help="write a Hugging Face dataset export")
    p_hf.add_argument("--out", default="hf/data")
    p_hf.set_defaults(func=cmd_export_hf)

    p_inv = sub.add_parser("inventory", help="print task, tool and DB counts per domain")
    p_inv.add_argument("--domain", choices=list_domains(), help="one domain (default: all)")
    p_inv.set_defaults(func=cmd_inventory)

    p_cmi = sub.add_parser("cmi", help="report Code-Mixing Index (CMI) stats")
    p_cmi.add_argument("--domain", choices=list_domains(), help="one domain (default: all)")
    p_cmi.add_argument(
        "--field", default=None, help="dotted task field to measure (default: user.instructions)"
    )
    p_cmi.add_argument(
        "--report", action="store_true", help="print domain x script CMI summary table"
    )
    p_cmi.set_defaults(func=cmd_cmi)

    p_vt = sub.add_parser(
        "verify-taskset", help="verify frozen taskset hashes, counts, and uniqueness"
    )
    p_vt.add_argument(
        "taskset_version", nargs="?", default="v1.0", help="taskset version (default: v1.0)"
    )
    p_vt.set_defaults(func=cmd_verify_taskset)

    p_rs = sub.add_parser(
        "run-suite", help="run domain x condition suite with shared budget and resume"
    )
    p_rs.add_argument("--agent", default="mock/perfect")
    p_rs.add_argument("--user", default="mock/user")
    p_rs.add_argument("--trials", type=int, default=1)
    p_rs.add_argument("--domains", default="all", help="comma-separated domains or 'all'")
    p_rs.add_argument("--conditions", default="C0,C1,C2,C3", help="comma-separated conditions")
    p_rs.add_argument("--budget", type=float, default=5.0)
    p_rs.add_argument("--out-dir", default=None)
    p_rs.add_argument("--cache-dir", default=None)
    p_rs.add_argument("--max-steps", type=int, default=30)
    p_rs.add_argument("--seed", type=int, default=0)
    p_rs.add_argument("--limit", type=int, default=None)
    p_rs.add_argument(
        "--max-wait",
        type=float,
        default=None,
        help="max total 429 retry wait seconds (default: 300 or BANGLATAU_MAX_WAIT_S)",
    )
    p_rs.add_argument("--dry-run", action="store_true")
    p_rs.add_argument(
        "--pre-normalize",
        "--normalize-banglish",
        dest="pre_normalize",
        action="store_true",
        help="pre-normalize Banglish user turns with banglish-normalizer (aliases: --pre-normalize, --normalize-banglish)",
    )
    p_rs.add_argument(
        "--perturb-seed",
        type=int,
        default=None,
        help="deterministically perturb names, phones, BDT amounts, dates and ids",
    )
    p_rs.set_defaults(func=cmd_run_suite)

    p_cmp = sub.add_parser(
        "compare", help="paired cross-condition comparison with bootstrap 95%% CI"
    )
    p_cmp.add_argument("paths", nargs="*", help="result files or directories (default: results/)")
    p_cmp.add_argument("--resamples", type=int, default=10_000)
    p_cmp.add_argument("--seed", type=int, default=0)
    p_cmp.add_argument("--out", default=None)
    p_cmp.set_defaults(func=cmd_compare)

    p_es = sub.add_parser("export-summary", help="export summary.csv from result JSON files")
    p_es.add_argument("paths", nargs="*", help="result files or directories (default: results/)")
    p_es.add_argument("--out", default=None)
    p_es.set_defaults(func=cmd_export_summary)

    p_mcp = sub.add_parser("mcp", help="MCP stdio server for live episode evaluation")
    p_mcp.add_argument("action", choices=["serve"], nargs="?", default="serve")
    p_mcp.add_argument(
        "--pre-normalize",
        "--normalize-banglish",
        dest="pre_normalize",
        action="store_true",
        help="enable banglish-normalizer pre-normalization by default in MCP sessions",
    )
    p_mcp.set_defaults(func=cmd_mcp)

    # v3.0 spelling kept as a top-level command: `banglatau mcp-serve`.
    p_mcp_serve = sub.add_parser(
        "mcp-serve", help="alias of `banglatau mcp serve` (MCP stdio server)"
    )
    p_mcp_serve.add_argument(
        "--pre-normalize",
        "--normalize-banglish",
        dest="pre_normalize",
        action="store_true",
        help="enable banglish-normalizer pre-normalization by default in MCP sessions",
    )
    p_mcp_serve.set_defaults(func=cmd_mcp)

    p_stats = sub.add_parser(
        "stats",
        help="compute 95%% bootstrap CIs and paired McNemar's test p-values for --pre-normalize ablations",
    )
    p_stats.add_argument("--baseline", nargs="*", default=None, help="baseline result paths")
    p_stats.add_argument(
        "--normalized", nargs="*", default=None, help="--pre-normalize result paths"
    )
    p_stats.add_argument("--resamples", type=int, default=10_000)
    p_stats.add_argument("--seed", type=int, default=0)
    p_stats.set_defaults(func=cmd_stats)



    p_ew = sub.add_parser("export-web", help="signed banglatau-data.json for web")
    p_ew.add_argument("paths", nargs="*", default=None)
    p_ew.add_argument("--out", default=None)
    p_ew.set_defaults(func=cmd_export_web)

    p_sub = sub.add_parser(
        "export-submission",
        help="generate signed JSON evaluation bundles for web/public/data/banglatau-data.json",
    )
    p_sub.add_argument("paths", nargs="*", help="result files or directories (default: results/)")
    p_sub.add_argument("--out", default=None, help="output JSON path (default: web/public/data/banglatau-data.json)")
    p_sub.add_argument(
        "--models",
        default=None,
        help="comma-separated Ollama model tags (default: qwen3.5:9b,qwen2.5:7b,gemma2:9b,llama3.1:8b)",
    )
    p_sub.add_argument("--all-models", action="store_true", help="include non-Ollama / other models")
    p_sub.set_defaults(func=cmd_export_submission)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyError as exc:  # unknown condition/domain
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
