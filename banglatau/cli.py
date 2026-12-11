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

Everything is offline by default: ``run`` uses ``mock/perfect`` and a mock
simulator, so CI and demos never touch a paid API.  Real agent runs without an
explicit ``--user`` use the pinned reference simulator from
:mod:`banglatau.defaults`; the resolved model is recorded in every result.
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
from banglatau.defaults import DEFAULT_USER_MODEL
from banglatau.domains import list_all_domains, list_domains, load_domain
from banglatau.leaderboard import build_leaderboard, render_markdown, write_leaderboard
from banglatau.oracle import run_oracle, run_oracle_all, summarize
from banglatau.paths import results_dir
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
        report = run_oracle_all(root=root, include_expanded=True)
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
    if args.task_ids is not None:
        parsed_ids = [t.strip() for t in args.task_ids.split(",") if t.strip()]
        if not parsed_ids:
            raise SystemExit("--task-ids was given but contains no task ids")
    else:
        parsed_ids = None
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
        task_ids=parsed_ids,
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
        from banglatau.paths import repo_root

        site_html = repo_root() / "leaderboard" / "site" / "index.html"
        data_json = repo_root() / "leaderboard" / "data" / "banglatau-data.json"
        _print_json(
            {
                "entries": len(entries),
                "markdown": str(path),
                "data_json": str(data_json),
                "site_html": str(site_html),
            }
        )
        return 0
    print(render_markdown())
    return 0


def cmd_conditions(args: argparse.Namespace) -> int:
    print(conditions_as_json(include_extended=bool(getattr(args, "all", False))))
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
    versions = list(args.taskset_versions) or ["v1.0"]
    results = [verify_taskset(v) for v in versions]
    if len(results) == 1:
        _print_json(results[0])
        return 0 if results[0]["ok"] else 1
    ok = all(r["ok"] for r in results)
    _print_json({"ok": ok, "results": results})
    return 0 if ok else 1


def cmd_annotate(args: argparse.Namespace) -> int:
    from banglatau.annotate import evaluate_annotations, export_blind_samples

    if args.annotate_action == "export":
        src = [Path(p) for p in args.inputs] if args.inputs else [results_dir()]
        res = export_blind_samples(
            src,
            Path(args.out),
            max_samples=args.max_samples,
            seed=args.seed,
        )
        _print_json(res)
        return 0
    rep = evaluate_annotations(
        Path(args.annotated_file),
        out_report=Path(args.out) if args.out else None,
    )
    _print_json(rep)
    return 0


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
    task_ids_by_domain: dict[str, list[str]] | None = None
    if args.task_ids_file:
        ids_path = Path(args.task_ids_file)
        try:
            raw = json.loads(ids_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"cannot read --task-ids-file {ids_path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise SystemExit("--task-ids-file must contain a JSON object {domain: [task_id]}")
        task_ids_by_domain = {}
        for domain, ids in raw.items():
            if not isinstance(ids, list) or not all(isinstance(task_id, str) for task_id in ids):
                raise SystemExit("--task-ids-file values must be lists of task id strings")
            cleaned = [task_id.strip() for task_id in ids]
            if not cleaned or any(not task_id for task_id in cleaned):
                raise SystemExit(
                    f"--task-ids-file entry for {domain!r} must contain at least one task id"
                )
            task_ids_by_domain[str(domain)] = cleaned
        # The file is authoritative for this suite: it must cover every
        # requested domain, contain no unknown domains, and reference only
        # existing tasks. Validate before any cell runs.
        unknown_domains = sorted(set(task_ids_by_domain) - set(dom_list))
        if unknown_domains:
            raise SystemExit(
                f"--task-ids-file contains domains not in --domains: {unknown_domains}"
            )
        missing_domains = [d for d in dom_list if d not in task_ids_by_domain]
        if missing_domains:
            raise SystemExit(
                f"--task-ids-file has no entry for requested domains: {missing_domains}"
            )
        for domain_name, ids in task_ids_by_domain.items():
            known = {task.id for task in load_tasks(domain_name)}
            unknown = sorted(set(ids) - known)
            if unknown:
                raise SystemExit(
                    f"--task-ids-file has unknown task ids for {domain_name}: {unknown[:10]}"
                )

    def _task_count(domain_name: str) -> int:
        tasks = load_tasks(domain_name)
        if task_ids_by_domain and domain_name in task_ids_by_domain:
            wanted = set(task_ids_by_domain[domain_name])
            count = sum(1 for task in tasks if task.id in wanted)
        else:
            count = len(tasks)
        return min(count, args.limit) if args.limit is not None else count

    total_tasks = sum(_task_count(d) for d in dom_list)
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
        task_ids_by_domain=task_ids_by_domain,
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




def cmd_publish(args: argparse.Namespace) -> int:
    from banglatau.observatory_db import ObservatoryPublisher

    publisher = ObservatoryPublisher()
    result = publisher.publish_run(Path(args.run_dir), dry_run=bool(args.dry_run))
    _print_json(result.as_dict())
    return 0 if result.ok else 1
def cmd_serve_mcp(args: argparse.Namespace) -> int:
    from banglatau.mcp_server import serve_stdio

    root = _domains_root(getattr(args, "root", None))
    return serve_stdio(
        domain_name=args.domain,
        task_id=args.task_id,
        condition_name=args.condition,
        domains_root=root,
    )


def cmd_generate_live(args: argparse.Namespace) -> int:
    from banglatau.live import generate_live_suite

    res = generate_live_suite(args.seed, Path(args.out), count_per_domain=args.count)
    _print_json(res)
    return 0


def cmd_verify_live(args: argparse.Namespace) -> int:
    from banglatau.live import verify_live_suite

    res = verify_live_suite(Path(args.live_dir))
    _print_json(res)
    return 0 if res["ok"] else 1


def cmd_init_domain(args: argparse.Namespace) -> int:
    from banglatau.paths import domains_dir

    slug = args.slug.strip().lower()
    target = (Path(args.out) if args.out else domains_dir()) / slug
    target.mkdir(parents=True, exist_ok=True)
    db_sample = {"meta": {"brand": f"Synthetic {slug.title()}", "currency": "BDT", "today": "2026-12-06"}, "records": []}
    (target / "db.json").write_text(json.dumps(db_sample, indent=2) + "\n", encoding="utf-8")
    (target / "policy.en.md").write_text(f"# Synthetic {slug.title()} Policy\n", encoding="utf-8")
    (target / "policy.bn.md").write_text(f"# কৃত্রিম {slug.title()} নীতিমালা\n", encoding="utf-8")
    (target / "tools.py").write_text(
        'from __future__ import annotations\nfrom typing import Any\nfrom pydantic import BaseModel\n'
        'from banglatau.domain_api import ToolSpec, tool\n\nREAD: dict[str, ToolSpec] = {}\n'
        'WRITE: dict[str, ToolSpec] = {}\nTOOLS: dict[str, ToolSpec] = {}\n\nclass PingArgs(BaseModel):\n    pass\n\n'
        '@tool(READ, "ping", description="Read status.", description_bn="অবস্থা দেখুন।", mutating=False)\n'
        'def ping(db: dict[str, Any], args: PingArgs) -> dict[str, Any]:\n    return {"ok": True}\n\n'
        'TOOLS.update(READ)\n',
        encoding="utf-8",
    )
    _print_json({"ok": True, "domain_dir": str(target)})
    return 0


def cmd_attest_export(args: argparse.Namespace) -> int:
    from banglatau.attest import export_attestation_bundle

    rpaths = [Path(p) for p in args.results]
    bpath, apath = export_attestation_bundle(
        rpaths, Path(args.out), reproduced_in_ci=bool(args.reproduced)
    )
    _print_json({"ok": True, "bundle": str(bpath), "attestation": str(apath)})
    return 0


def cmd_attest_verify(args: argparse.Namespace) -> int:
    from banglatau.attest import verify_attestation_bundle

    ver = verify_attestation_bundle(Path(args.bundle), reproduced_verified=bool(args.reproduced))
    _print_json(ver.as_dict())
    return 0 if ver.ok else 1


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


def cmd_proxy(args: argparse.Namespace) -> int:
    import json
    import os
    import sys

    from banglatau.proxy import (
        BudgetExceededError,
        BudgetTracker,
        proxy_request,
        set_budget_tracker,
    )

    upstream = args.upstream_url or os.environ.get("BANGLATAU_PROXY_URL", "")
    budget = args.budget
    model = args.model

    if not upstream and not model:
        print("Usage: banglatau proxy [--upstream-url URL] [--model MODEL] [--budget USD]")
        print("\nOptions:")
        print("  --upstream-url  Proxy base URL")
        print("  --model         Model name for pricing")
        print("  --budget        USD budget cap")
        return 0

    if budget is not None:
        from banglatau.proxy import BudgetTracker, set_budget_tracker
        tracker = BudgetTracker(cap_usd=budget)
        set_budget_tracker(tracker)

    if args.command == "oracle":
        print(f"Proxy mode: upstream={upstream or 'default'}, model={model or 'default'}, budget=${budget or 0}")
        return 0

    payload = {}
    if args.prompt:
        payload["messages"] = [{"role": "user", "content": args.prompt}]
    if args.model:
        payload["model"] = args.model

    try:
        result = proxy_request(
            endpoint="/v1/chat/completions",
            payload=payload,
            upstream_url=upstream,
            model=model or "",
            budget_usd=budget or 0.0,
        )
        print(json.dumps(result, indent=2))
        return 0
    except BudgetExceededError as e:
        print(f"BudgetExceededError: {e}", file=sys.stderr)
        return 5
    except Exception as e:
        print(f"Proxy error: {e}", file=sys.stderr)
        return 1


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


def cmd_diagnose(args: argparse.Namespace) -> int:
    from banglatau.verify.causal import diagnose_run_file

    report = diagnose_run_file(args.run)
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _print_json(report)
    return 0


def cmd_replay_import(args: argparse.Namespace) -> int:
    from banglatau.field import compile_field_logs

    episodes = compile_field_logs(args.input, args.out)
    _print_json(
        {
            "ok": True,
            "imported_episodes": len(episodes),
            "output_path": str(args.out) if args.out else None,
        }
    )
    return 0


def cmd_artifacts(args: argparse.Namespace) -> int:
    """Generate LaTeX and BibTeX research artifacts."""
    from banglatau.artifacts import generate_all_artifacts

    output_dir = Path(args.out) if args.out else Path("artifacts")

    if not output_dir.exists():
        output_dir.mkdir(parents=True, exist_ok=True)

    generated = generate_all_artifacts(Path("tests/golden_fixtures.jsonl"), output_dir)

    print(f"Generated {len(generated)} artifact files:")
    for name, path in generated.items():
        print(f"  - {name}: {path}")

    return 0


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
    p_run.add_argument("--domain", required=True, choices=list_all_domains())
    p_run.add_argument(
        "--condition",
        default="C2",
        help="C0|C1|C2|C3 or alias (en, bn-user, banglish-user, bn-full)",
    )
    p_run.add_argument("--agent", default="mock/perfect", help="mock/perfect or a LiteLLM model id")
    p_run.add_argument(
        "--user",
        default=None,
        help=(
            "mock/user or a LiteLLM model id. Default: mock/user for mock/dry "
            f"runs, otherwise the pinned {DEFAULT_USER_MODEL}"
        ),
    )
    p_run.add_argument("--trials", type=int, default=1)
    p_run.add_argument("--seed", type=int, default=0)
    p_run.add_argument("--max-steps", type=int, default=30)
    p_run.add_argument(
        "--budget",
        type=float,
        default=None,
        help="USD budget guard (default: BANGLATAU_BUDGET_USD or $50)",
    )
    p_run.add_argument("--dry-run", action="store_true", help="mark results as a dry run")
    p_run.add_argument("--limit", type=int, default=None, help="limit to first N tasks")
    p_run.add_argument(
        "--task-ids",
        default=None,
        help="comma-separated task ids to run (must belong to --domain)",
    )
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
    p_cond.add_argument(
        "--all", action="store_true", help="include extended conditions C4-C9 alongside C0-C3"
    )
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
        "taskset_versions", nargs="*", help="taskset version(s) (default: v1.0)"
    )
    p_vt.set_defaults(func=cmd_verify_taskset)

    p_ann = sub.add_parser("annotate", help="export blind human samples or evaluate agreement")
    ann_sub = p_ann.add_subparsers(dest="annotate_action", required=True)
    p_ann_exp = ann_sub.add_parser("export", help="export stratified blind trajectory samples")
    p_ann_exp.add_argument("--in", dest="inputs", nargs="*", help="result files or dirs")
    p_ann_exp.add_argument("--out", default="eval/human/export", help="output directory")
    p_ann_exp.add_argument("--max-samples", type=int, default=100)
    p_ann_exp.add_argument("--seed", type=int, default=42)
    p_ann_exp.set_defaults(func=cmd_annotate)

    p_ann_eval = ann_sub.add_parser("evaluate", help="compute kappa/alpha vs human labels")
    p_ann_eval.add_argument("annotated_file", help="annotated blind_samples.jsonl")
    p_ann_eval.add_argument("--out", default=None, help="report JSON path")
    p_ann_eval.set_defaults(func=cmd_annotate)

    p_rs = sub.add_parser(
        "run-suite", help="run domain x condition suite with shared budget and resume"
    )
    p_rs.add_argument("--agent", default="mock/perfect")
    p_rs.add_argument(
        "--user",
        default=None,
        help=(
            "mock/user or a LiteLLM model id. Default: mock/user for mock/dry "
            f"runs, otherwise the pinned {DEFAULT_USER_MODEL}"
        ),
    )
    p_rs.add_argument("--trials", type=int, default=1)
    p_rs.add_argument("--domains", default="all", help="comma-separated domains or 'all'")
    p_rs.add_argument("--conditions", default="C0,C1,C2,C3", help="comma-separated conditions")
    p_rs.add_argument(
        "--budget",
        type=float,
        default=None,
        help="USD budget guard (default: BANGLATAU_BUDGET_USD or $50)",
    )
    p_rs.add_argument("--out-dir", default=None)
    p_rs.add_argument("--cache-dir", default=None)
    p_rs.add_argument("--max-steps", type=int, default=30)
    p_rs.add_argument("--seed", type=int, default=0)
    p_rs.add_argument("--limit", type=int, default=None)
    p_rs.add_argument(
        "--task-ids-file",
        default=None,
        help=(
            "JSON map {domain: [task_id, ...]} to restrict each cell; "
            "must contain every requested domain"
        ),
    )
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

    p_mcp = sub.add_parser("serve-mcp", help="expose a task episode over stdio MCP JSON-RPC")
    p_mcp.add_argument("--domain", required=True)
    p_mcp.add_argument("--task-id", default=None)
    p_mcp.add_argument("--condition", default="C2")
    p_mcp.add_argument("--root", default=None)
    p_mcp.set_defaults(func=cmd_serve_mcp)

    p_gl = sub.add_parser("generate-live", help="generate a seeded anti-contamination live suite")
    p_gl.add_argument("--seed", required=True)
    p_gl.add_argument("--out", required=True)
    p_gl.add_argument("--count", type=int, default=4)
    p_gl.set_defaults(func=cmd_generate_live)

    p_vl = sub.add_parser("verify-live", help="verify a generated live suite")
    p_vl.add_argument("live_dir")
    p_vl.set_defaults(func=cmd_verify_live)

    p_id = sub.add_parser("init-domain", help="scaffold a new synthetic domain directory")
    p_id.add_argument("slug")
    p_id.add_argument("--out", default=None)
    p_id.set_defaults(func=cmd_init_domain)

    p_att = sub.add_parser("attest", help="export or verify cryptographic submission bundles")
    att_sub = p_att.add_subparsers(dest="attest_cmd", required=True)
    p_ae = att_sub.add_parser("export", help="export bundle.tar.gz + attestation.json")
    p_ae.add_argument("results", nargs="+", help="result JSON files to bundle")
    p_ae.add_argument("--out", required=True, help="output directory")
    p_ae.add_argument("--reproduced", action="store_true")
    p_ae.set_defaults(func=cmd_attest_export)
    p_av = att_sub.add_parser("verify", help="verify bundle.tar.gz and assign badge")
    p_av.add_argument("bundle", help="path to bundle.tar.gz")
    p_av.add_argument("--reproduced", action="store_true")
    p_av.set_defaults(func=cmd_attest_verify)

    p_diag = sub.add_parser("diagnose", help="run causal attribution & invariant check on a run artifact")
    p_diag.add_argument("--run", required=True, help="path to run artifact JSON")
    p_diag.add_argument("--out", default=None, help="optional output JSON path")
    p_diag.set_defaults(func=cmd_diagnose)

    p_ri = sub.add_parser("replay-import", help="scrub PII from production JSONL logs into C22 episodes")
    p_ri.add_argument("--input", required=True, help="path to raw support logs JSONL")
    p_ri.add_argument("--out", default=None, help="optional output JSONL path")
    p_ri.set_defaults(func=cmd_replay_import)


    p_proxy = sub.add_parser("proxy", help="run eval proxy with budget-guided routing")
    p_proxy.add_argument("--upstream-url", default=None, help="Proxy base URL (overrides BANGLATAU_PROXY_URL)")
    p_proxy.add_argument("--model", default=None, help="Model name for pricing")
    p_proxy.add_argument("--budget", type=float, default=None, help="USD budget cap")
    p_proxy.add_argument("--prompt", default=None, help="Prompt to send to model")
    p_proxy.set_defaults(func=cmd_proxy)

    p_art = sub.add_parser("artifacts", help="generate LaTeX and BibTeX research artifacts")
    p_art.add_argument("--out", default="artifacts", help="output directory")
    p_art.set_defaults(func=cmd_artifacts)

    p_pub = sub.add_parser(
        "publish",
        help="publish a verified run to Observatory DB (Supabase RPC) or write a local dry-run payload",
    )
    p_pub.add_argument("--run-dir", required=True, help="Run directory containing provenance.json and *.jsonl trajectories")
    p_pub.add_argument("--dry-run", action="store_true", help="Do not call Supabase; write local payload only")
    p_pub.set_defaults(func=cmd_publish)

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
