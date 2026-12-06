"""Budget-guarded C0-C3 baseline matrix runner for BanglaTau (issue #33).

Supports local Ollama models (defaulting to ``num_ctx >= 16384``) and LiteLLM
budget models with shared ``BANGLATAU_BUDGET_USD`` capping, checkpointed
resume via ``--out-dir`` + ``--cache-dir``, and conservative ``--dry-run`` cost
estimation before spending anything.

Examples:
    # 1. Dry-run cost & episode estimation (local Ollama default):
    uv run python scripts/run_baseline_matrix.py --ollama-model qwen2.5:7b --dry-run

    # 2. Run local Ollama baseline across all domains & C0-C3:
    BANGLATAU_OLLAMA_NUM_CTX=16384 uv run python scripts/run_baseline_matrix.py \\
      --ollama-model qwen2.5:7b --trials 1 --execute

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
from banglatau.runner import is_mock_agent, run_suite
from banglatau.schema import load_tasks

DEFAULT_CONDITIONS = ("C0", "C1", "C2", "C3")

# Conservative per-episode USD estimates (~3k input + ~600 output tokens) for
# dry-run planning only; actual runs track provider-reported response_cost.
_EST_USD_PER_EPISODE: dict[str, float] = {
    "gpt-4o-mini": 0.0009,
    "gpt-4.1-mini": 0.0022,
    "gpt-4o": 0.015,
    "claude-3-5-haiku": 0.0048,
    "claude-3-haiku": 0.0015,
    "gemini-2.0-flash": 0.0006,
    "gemini-2.5-flash": 0.0010,
}


def estimate_episode_cost_usd(model_spec: str) -> float:
    """Conservative offline per-episode cost estimate for ``--dry-run`` planning."""
    if is_mock_agent(model_spec) or is_ollama_model(model_spec):
        return 0.0
    low = model_spec.lower()
    for needle, rate in _EST_USD_PER_EPISODE.items():
        if needle in low:
            return rate
    return 0.005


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
        description="Run or plan a budget-guarded, resumable C0-C3 baseline matrix across BanglaTau domains."
    )
    p.add_argument(
        "--agent",
        default=None,
        help="Agent model spec (e.g. ollama/qwen2.5:7b, openai/gpt-4o-mini)",
    )
    p.add_argument(
        "--ollama-model",
        default=None,
        help="Shortcut for local Ollama agent & user (e.g. qwen2.5:7b -> ollama/qwen2.5:7b)",
    )
    p.add_argument("--user", default=None, help="User simulator model spec (defaults to --agent)")
    p.add_argument("--domains", default="all", help="Comma-separated domains or 'all'")
    p.add_argument(
        "--conditions",
        default=",".join(DEFAULT_CONDITIONS),
        help="Comma-separated conditions (C0-C3)",
    )
    p.add_argument("--trials", type=int, default=1, help="Trials per task (default: 1)")
    p.add_argument("--limit", type=int, default=None, help="Optional per-domain task cap")
    p.add_argument(
        "--budget-usd",
        type=float,
        default=None,
        help="Shared USD cap (default: BANGLATAU_BUDGET_USD or 2.50)",
    )
    p.add_argument("--max-steps", type=int, default=30)
    p.add_argument("--max-wait", type=float, default=None, help="Max total 429 retry wait seconds")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out-dir", default=None, help="Checkpoint output directory")
    p.add_argument("--cache-dir", default=".banglatau_cache", help="Response cache dir for resume")
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print plan + cost estimate without making model API calls (also the default unless --execute is passed).",
    )
    p.add_argument(
        "--execute",
        action="store_true",
        help="Invoke model endpoints under --budget-usd.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.ollama_model:
        tag = args.ollama_model
        agent_spec = tag if tag.startswith(("ollama/", "ollama_chat/")) else f"ollama/{tag}"
    elif args.agent:
        agent_spec = args.agent
    else:
        agent_spec = "ollama/qwen2.5:7b"
    user_spec = args.user or agent_spec
    budget_usd = args.budget_usd if args.budget_usd is not None else _default_budget_usd()

    dom_list = (
        list_domains()
        if args.domains == "all"
        else [d.strip() for d in args.domains.split(",") if d.strip()]
    )
    cond_list = [get_condition(c.strip()).id for c in args.conditions.split(",") if c.strip()]

    if is_ollama_model(agent_spec) or is_ollama_model(user_spec):
        os.environ.setdefault("BANGLATAU_OLLAMA_NUM_CTX", str(DEFAULT_OLLAMA_NUM_CTX))

    slug = agent_spec.replace("/", "_").replace(":", "_")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.out_dir) if args.out_dir else (results_dir() / "baselines" / f"{slug}_{stamp}")
    cache_dir = Path(args.cache_dir) if args.cache_dir else None

    task_count = sum(
        min(len(load_tasks(d)), args.limit) if args.limit is not None else len(load_tasks(d))
        for d in dom_list
    )
    total_episodes = task_count * len(cond_list) * args.trials
    est_cost = round(
        total_episodes * (estimate_episode_cost_usd(agent_spec) + estimate_episode_cost_usd(user_spec)),
        4,
    )
    execute_live = bool(args.execute) and not bool(args.dry_run)
    plan = {
        "mode": "execute" if execute_live else "dry-run",
        "agent": agent_spec,
        "user": user_spec,
        "domains": dom_list,
        "conditions": cond_list,
        "tasks_per_condition": task_count,
        "trials": args.trials,
        "total_episodes": total_episodes,
        "estimated_cost_usd": est_cost,
        "budget_usd": budget_usd,
        "within_budget": est_cost <= budget_usd,
        "ollama_num_ctx": (
            int(os.environ.get("BANGLATAU_OLLAMA_NUM_CTX", DEFAULT_OLLAMA_NUM_CTX))
            if is_ollama_model(agent_spec) or is_ollama_model(user_spec)
            else None
        ),
        "out_dir": str(out_dir),
        "cache_dir": str(cache_dir) if cache_dir else None,
    }
    print(json.dumps({"plan": plan}, ensure_ascii=False, indent=2))

    if not execute_live:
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
        agent=agent_spec,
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
