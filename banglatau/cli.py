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
from banglatau.annotate import evaluate_annotations, export_blind_sample
from banglatau.cmi import CMIStats, compute_cmi, load_cmi_config
from banglatau.compare import (
    compare_results,
    export_summary_csv,
    render_compare_markdown,
)
from banglatau.conditions import conditions_as_json
from banglatau.domains import list_domains, load_domain
from banglatau.leaderboard import build_leaderboard, render_markdown, write_leaderboard, write_site
from banglatau.mcp_server import serve_mcp
from banglatau.oracle import run_oracle, run_oracle_all, summarize
from banglatau.paths import repo_root, results_dir
from banglatau.runner import RunConfig, run_experiment, run_suite, summarize_result
from banglatau.schema import load_tasks
from banglatau.tasksets import load_manifest, verify_taskset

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
        if root is None:
            eval_dir = repo_root() / "eval"
            if eval_dir.is_dir():
                eval_packs: dict[str, Any] = {}
                for pack_dir in sorted(eval_dir.iterdir()):
                    dom_dir = pack_dir / "domains"
                    if pack_dir.is_dir() and dom_dir.is_dir():
                        pack_rep = run_oracle_all(root=dom_dir)
                        pack_sum = summarize(pack_rep)
                        eval_packs[pack_dir.name] = pack_sum
                        if not pack_sum["ok"]:
                            summary["ok"] = False
                if eval_packs:
                    summary["eval_packs"] = eval_packs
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
    )
    result = run_experiment(config, out=out)
    summary = summarize_result(result)
    summary["result_file"] = str(out)
    _print_json(summary)
    return 0


def _default_out_path(args: argparse.Namespace) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_agent = args.agent.replace("/", "-").replace(":", "-")
    return results_dir() / f"{stamp}_{args.domain}_{args.condition}_{safe_agent}.json"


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
        site_path = write_site()
        _print_json({"entries": len(entries), "markdown": str(path), "site": str(site_path)})
        return 0
    print(render_markdown())
    return 0


def cmd_conditions(args: argparse.Namespace) -> int:
    print(conditions_as_json(include_extended=getattr(args, "extended", False)))
    return 0


def cmd_tasks(args: argparse.Namespace) -> int:
    names = [args.domain] if args.domain else list_domains()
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
        list_domains()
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


def cmd_annotate(args: argparse.Namespace) -> int:
    if args.annotate_action == "export":
        paths = [Path(p) for p in args.paths] if args.paths else [results_dir()]
        out_csv = Path(args.out)
        out_jsonl = Path(args.jsonl) if args.jsonl else out_csv.with_suffix(".jsonl")
        summary = export_blind_sample(
            paths,
            out_csv=out_csv,
            out_jsonl=out_jsonl,
            n=args.n,
            seed=args.seed,
        )
        _print_json(summary)
        return 0
    report = evaluate_annotations(
        Path(args.csv_path),
        out_json=Path(args.out) if args.out else None,
        out_md=Path(args.md) if args.md else None,
    )
    _print_json(report)
    return 0


def cmd_export_hf(args: argparse.Namespace) -> int:
    from banglatau.tasksets import _default_dom_root

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    taskset_arg = getattr(args, "taskset", "v1.0")
    versions = (
        [
            "v1.0",
            "v2.0",
            "v3.0",
            "v3.0-safe",
            "v4.0-vision",
            "v4.0-voice",
            "v4.0-chrono",
            "v4.0-org",
        ]
        if taskset_arg == "all"
        else [taskset_arg]
    )
    data_file = out / "tasks.jsonl"
    total = 0
    with data_file.open("w", encoding="utf-8") as fh:
        for ver in versions:
            dom_root = _default_dom_root(ver)
            for name in list_domains(root=dom_root):
                for task in load_tasks(name, root=dom_root):
                    row = {
                        "taskset_version": ver,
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
    expected_total = sum(int(load_manifest(ver)["total_tasks"]) for ver in versions)
    if total != expected_total:
        raise ValueError(
            f"export-hf row count {total} does not match manifest total {expected_total}"
        )
    if len(versions) == 1:
        manifest = load_manifest(versions[0])
        (out / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    _print_json({"out": str(out), "rows": total, "taskset_version": taskset_arg})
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


def cmd_serve_mcp(args: argparse.Namespace) -> int:
    serve_mcp(
        args.domain,
        task_id=args.task_id,
        condition=args.condition,
        root=Path(args.root) if args.root else None,
    )
    return 0


def cmd_generate_live(args: argparse.Namespace) -> int:
    from banglatau.live import generate_live_split

    res = generate_live_split(
        args.seed,
        Path(args.out),
        count_per_domain=args.count,
    )
    _print_json(res)
    return 0


def cmd_verify_live(args: argparse.Namespace) -> int:
    from banglatau.live import verify_live_split

    res = verify_live_split(Path(args.dir))
    _print_json(res)
    return 0 if res["ok"] else 1


def cmd_init_domain(args: argparse.Namespace) -> int:
    from banglatau.scaffold import init_domain

    res = init_domain(args.name, out_root=Path(args.out))
    _print_json(res)
    return 0


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="banglatau",
        description="BanglaTau: a Tool-Agent-User benchmark for Bangla and Banglish agents.",
    )
    parser.add_argument("--version", action="version", version=f"banglatau {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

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
    p_run.add_argument("--domain", required=True, help="domain name (e.g. mfs, logistics, utility, cross_domain)")
    p_run.add_argument(
        "--condition",
        default="C2",
        help="C0|C1|C2|C3 or alias (en, bn-user, banglish-user, bn-full)",
    )
    p_run.add_argument("--agent", default="mock/perfect", help="mock/perfect or a LiteLLM model id")
    p_run.add_argument("--user", default="mock/user", help="mock/user or a LiteLLM model id")
    p_run.add_argument("--trials", type=int, default=1)
    p_run.add_argument("--seed", type=int, default=0)
    p_run.add_argument("--max-steps", type=int, default=30)
    p_run.add_argument("--budget", type=float, default=5.0, help="USD budget guard")
    p_run.add_argument("--dry-run", action="store_true", help="mark results as a dry run")
    p_run.add_argument("--limit", type=int, default=None, help="limit to first N tasks")
    p_run.add_argument(
        "--max-wait",
        type=float,
        default=None,
        help="max total 429 retry wait seconds (default: 300 or BANGLATAU_MAX_WAIT_S)",
    )
    p_run.add_argument("--out", help="result JSON path")
    p_run.set_defaults(func=cmd_run)

    p_score = sub.add_parser("score", help="summarise a result file")
    p_score.add_argument("result")
    p_score.add_argument("--per-task", action="store_true")
    p_score.set_defaults(func=cmd_score)

    p_lb = sub.add_parser("leaderboard", help="build or show the leaderboard")
    p_lb.add_argument("action", choices=["build", "show"], nargs="?", default="show")
    p_lb.set_defaults(func=cmd_leaderboard)

    p_cond = sub.add_parser("conditions", help="print the condition matrix")
    p_cond.add_argument("--extended", action="store_true", help="include v2.0 C4-C6 stress conditions")
    p_cond.set_defaults(func=cmd_conditions)

    p_tasks = sub.add_parser("tasks", help="count tasks per domain")
    p_tasks.add_argument("--domain")
    p_tasks.add_argument("--ids", action="store_true")
    p_tasks.set_defaults(func=cmd_tasks)

    p_hf = sub.add_parser("export-hf", help="write a Hugging Face dataset export")
    p_hf.add_argument("--out", default="hf/data")
    p_hf.add_argument(
        "--taskset",
        default="v1.0",
        choices=[
            "v1.0",
            "v2.0",
            "v3.0",
            "v3.0-safe",
            "v4.0-vision",
            "v4.0-voice",
            "v4.0-chrono",
            "v4.0-org",
            "all",
        ],
    )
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

    p_ann = sub.add_parser("annotate", help="blind human annotation export & judge calibration")
    ann_sub = p_ann.add_subparsers(dest="annotate_action", required=True)
    p_ann_exp = ann_sub.add_parser("export", help="export stratified blind annotation CSV/JSONL")
    p_ann_exp.add_argument("paths", nargs="*", help="result files or directories (default: results/)")
    p_ann_exp.add_argument("--out", default="eval/human/blind_sample.csv")
    p_ann_exp.add_argument("--jsonl", default=None)
    p_ann_exp.add_argument("--n", type=int, default=40)
    p_ann_exp.add_argument("--seed", type=int, default=0)
    p_ann_exp.set_defaults(func=cmd_annotate)

    p_ann_eval = ann_sub.add_parser("evaluate", help="evaluate human annotations vs rule/judge")
    p_ann_eval.add_argument("csv_path", help="annotated CSV file path")
    p_ann_eval.add_argument("--out", default=None, help="output JSON path (default: results/calibration_report.json)")
    p_ann_eval.add_argument("--md", default=None, help="optional Markdown calibration summary path")
    p_ann_eval.set_defaults(func=cmd_annotate)

    p_mcp = sub.add_parser(
        "serve-mcp", help="expose a BanglaTau domain/task sandbox as an MCP stdio server"
    )
    p_mcp.add_argument("--domain", required=True, help="domain name (e.g. mfs, telecom, logistics)")
    p_mcp.add_argument("--task-id", default=None, help="optional task ID (defaults to first task)")
    p_mcp.add_argument("--condition", default="C2", help="C0..C6 condition ID (default: C2)")
    p_mcp.add_argument("--root", default=None, help="optional alternate domains root path")
    p_mcp.set_defaults(func=cmd_serve_mcp)

    p_gl = sub.add_parser("generate-live", help="generate a contamination-free live split")
    p_gl.add_argument("--seed", required=True, help="quarter/cycle seed, e.g. 2026-Q4")
    p_gl.add_argument("--out", default="eval/v4.0-live", help="output root directory")
    p_gl.add_argument("--count", type=int, default=8, help="tasks per domain (default: 8)")
    p_gl.set_defaults(func=cmd_generate_live)

    p_vl = sub.add_parser("verify-live", help="verify oracle + manifest of a live split")
    p_vl.add_argument("--dir", required=True, help="live split directory, e.g. eval/v4.0-live/2026-Q4")
    p_vl.set_defaults(func=cmd_verify_live)

    p_init = sub.add_parser("init-domain", help="scaffold a runnable custom BanglaTau domain")
    p_init.add_argument("name", help="domain identifier (lowercase, e.g. ride_share)")
    p_init.add_argument("--out", default="eval/custom", help="parent domains root (default: eval/custom)")
    p_init.set_defaults(func=cmd_init_domain)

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
