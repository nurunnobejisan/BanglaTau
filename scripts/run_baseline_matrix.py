"""Budget-guarded C0-C3 baseline matrix runner for BanglaTau (issue #33).

Supports local Ollama models (enforcing ``num_ctx >= 16384``) and LiteLLM
budget models with shared ``BANGLATAU_BUDGET_USD`` capping and ``--cache-dir``
resume. Defaults to planning/dry-run unless ``--execute`` is passed so paid
APIs are never hit accidentally.

Examples:
    # 1. Inspect plan without making any model calls:
    uv run python scripts/run_baseline_matrix.py --agent ollama/qwen2.5:7b

    # 2. Run local Ollama baseline across all domains & C0-C3:
    BANGLATAU_OLLAMA_NUM_CTX=16384 uv run python scripts/run_baseline_matrix.py \\
      --agent ollama/qwen2.5:7b --user ollama/qwen2.5:7b --trials 1 --execute

    # 3. Run low-cost LiteLLM baseline capped at $2.50:
    BANGLATAU_BUDGET_USD=2.50 uv run python scripts/run_baseline_matrix.py \\
      --agent openai/gpt-4o-mini --user openai/gpt-4o-mini --trials 1 --execute
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from banglatau.agent import DEFAULT_OLLAMA_NUM_CTX, is_ollama_model
from banglatau.conditions import get_condition
from banglatau.domains import list_domains
from banglatau.paths import results_dir
from banglatau.runner import run_suite
from banglatau.schema import load_tasks

DEFAULT_CONDITIONS = ("C0", "C1", "C2", "C3")


def _default_budget_usd() -> float:
    raw = os.environ.get("BANGLATAU_BUDGET_USD")
    if not raw:
        return 2.50
    val = float(raw)
    if val < 0:
        raise ValueError(f"BANGLATAU_BUDGET_USD must be >= 0, got {val}")
    return val


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Run or plan a budget-guarded C0-C3 baseline matrix across BanglaTau domains."
    )
    p.add_argument("--agent", required=True, help="Agent model spec (e.g. ollama/qwen2.5:7b, openai/gpt-4o-mini)")
    p.add_argument("--user", default=None, help="User simulator model spec (defaults to --agent)")
    p.add_argument("--domains", default="all", help="Comma-separated domains or 'all'")
    p.add_argument("--conditions", default=",".join(DEFAULT_CONDITIONS), help="Comma-separated conditions (C0-C3)")
    p.add_argument("--trials", type=int, default=1, help="Trials per task (default: 1)")
    p.add_argument("--limit", type=int, default=None, help="Optional per-domain task cap (e.g. pilot slice)")
    p.add_argument("--budget-usd", type=float, default=None, help="Shared USD cap (default: BANGLATAU_BUDGET_USD or 2.50)")
    p.add_argument("--max-steps", type=int, default=30)
    p.add_argument("--max-wait", type=float, default=None, help="Max total 429 retry wait seconds")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out-dir", default=None, help="Output directory (default: results/baselines/<stamp>)")
    p.add_argument("--cache-dir", default=".banglatau_cache", help="Response cache dir for resume")
    p.add_argument(
        "--execute",
        action="store_true",
        help="Actually invoke model endpoints (without --execute, runs offline dry-run plan/validation).",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    user_spec = args.user or args.agent
    budget_usd = args.budget_usd if args.budget_usd is not None else _default_budget_usd()

    dom_list = (
        list_domains()
        if args.domains == "all"
        else [d.strip() for d in args.domains.split(",") if d.strip()]
    )
    cond_list = [get_condition(c.strip()).id for c in args.conditions.split(",") if c.strip()]

    if is_ollama_model(args.agent) or is_ollama_model(user_spec):
        os.environ.setdefault("BANGLATAU_OLLAMA_NUM_CTX", str(DEFAULT_OLLAMA_NUM_CTX))

    slug = args.agent.replace("/", "_").replace(":", "_")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.out_dir) if args.out_dir else (results_dir() / "baselines" / f"{slug}_{stamp}")
    cache_dir = Path(args.cache_dir) if args.cache_dir else None

    task_count = sum(
        min(len(load_tasks(d)), args.limit) if args.limit is not None else len(load_tasks(d))
        for d in dom_list
    )
    plan = {
        "mode": "execute" if args.execute else "dry-run",
        "agent": args.agent,
        "user": user_spec,
        "domains": dom_list,
        "conditions": cond_list,
        "tasks_per_condition": task_count,
        "trials": args.trials,
        "total_episodes": task_count * len(cond_list) * args.trials,
        "budget_usd": budget_usd,
        "ollama_num_ctx": os.environ.get("BANGLATAU_OLLAMA_NUM_CTX") if is_ollama_model(args.agent) else None,
        "out_dir": str(out_dir),
        "cache_dir": str(cache_dir) if cache_dir else None,
    }
    print(json.dumps({"plan": plan}, ensure_ascii=False, indent=2))

    if not args.execute:
        print(
            json.dumps(
                {
                    "status": "dry_run_only",
                    "hint": "Re-run with --execute to invoke models under BANGLATAU_BUDGET_USD.",
                },
                ensure_ascii=False,
            )
        )
        return 0

    summary = run_suite(
        agent=args.agent,
        user=user_spec,
        trials=args.trials,
        domains=dom_list,
        conditions=cond_list,
        budget_usd=budget_usd,
        out_dir=out_dir,
        cache_dir=cache_dir,
        max_steps=args.max_steps,
        seed=args.seed,
        dry_run=False,
        limit=args.limit,
        max_total_wait_s=args.max_wait,
    )
    print(json.dumps({"summary": summary}, ensure_ascii=False, indent=2))
    return 1 if summary.get("aborted_on_budget") or summary.get("aborted_on_daily_quota") else 0


if __name__ == "__main__":
    raise SystemExit(main())
