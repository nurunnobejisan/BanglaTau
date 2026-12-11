"""Resumable, checkpointed baseline matrix runner for BanglaTau (`v2.0+`).

Supports local Ollama (`num_ctx >= 16384`), LiteLLM provider specs, strict
`--budget-usd` caps, checkpointed resume, and `--dry-run` token/cost estimation
so zero paid API calls occur unless explicitly requested.

Usage::

    uv run python scripts/run_baseline_matrix.py --dry-run
    uv run python scripts/run_baseline_matrix.py --agents ollama/qwen2.5:7b --user ollama/qwen2.5:7b
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.agent import DEFAULT_OLLAMA_NUM_CTX, is_ollama_model  # noqa: E402
from banglatau.conditions import get_condition  # noqa: E402
from banglatau.domains import list_domains, load_domain  # noqa: E402
from banglatau.runner import run_suite  # noqa: E402

DEFAULT_LOCAL_AGENTS = ("ollama/qwen2.5:7b",)
# Conservative per-1M-token USD estimates used strictly for --dry-run cost planning
_COST_PER_1M_TOKENS_USD: dict[str, tuple[float, float]] = {
    "ollama": (0.0, 0.0),
    "mock": (0.0, 0.0),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "claude-3-5-haiku": (0.80, 4.00),
}


def _rate_for(model_spec: str) -> tuple[float, float]:
    low = model_spec.lower()
    if low.startswith(("ollama/", "ollama_chat/", "mock")):
        return (0.0, 0.0)
    for key, rate in _COST_PER_1M_TOKENS_USD.items():
        if key in low:
            return rate
    return (1.0, 3.0)


def estimate_matrix_plan(
    *,
    agents: list[str],
    user: str,
    domains: list[str],
    conditions: list[str],
    trials: int,
    limit: int | None = None,
    num_ctx: int = DEFAULT_OLLAMA_NUM_CTX,
) -> dict[str, Any]:
    """Deterministically estimate episode counts, tokens, and USD cost without API calls."""
    if num_ctx < DEFAULT_OLLAMA_NUM_CTX:
        raise ValueError(f"num_ctx must be >= {DEFAULT_OLLAMA_NUM_CTX}, got {num_ctx}")
    cells: list[dict[str, Any]] = []
    total_episodes = 0
    total_est_usd = 0.0
    user_in, user_out = _rate_for(user)

    for agent in agents:
        ag_in, ag_out = _rate_for(agent)
        for dom_name in domains:
            dom = load_domain(dom_name)
            n_tasks = min(len(dom.tasks), limit) if limit is not None else len(dom.tasks)
            for cond_raw in conditions:
                cond = get_condition(cond_raw)
                eps = n_tasks * trials
                # Average ~3,200 input + 450 output tokens per episode across multi-turn tool use
                est_usd = eps * (
                    (3200 * ag_in + 450 * ag_out + 1200 * user_in + 180 * user_out) / 1_000_000.0
                )
                total_episodes += eps
                total_est_usd += est_usd
                cells.append(
                    {
                        "agent": agent,
                        "user": user,
                        "domain": dom_name,
                        "condition": cond.id,
                        "n_tasks": n_tasks,
                        "trials": trials,
                        "episodes": eps,
                        "is_local_ollama": is_ollama_model(agent),
                        "num_ctx": num_ctx if is_ollama_model(agent) else None,
                        "estimated_cost_usd": round(est_usd, 4),
                    }
                )
    return {
        "total_cells": len(cells),
        "total_episodes": total_episodes,
        "estimated_total_cost_usd": round(total_est_usd, 4),
        "num_ctx": num_ctx,
        "cells": cells,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--agents",
        default=",".join(DEFAULT_LOCAL_AGENTS),
        help="Comma-separated agent model specs (default: ollama/qwen2.5:7b)",
    )
    parser.add_argument("--user", default="ollama/qwen2.5:7b", help="User simulator model spec")
    parser.add_argument("--domains", default="all", help="Comma-separated domains or 'all'")
    parser.add_argument("--conditions", default="C0,C1,C2,C3,C4,C5,C6")
    parser.add_argument("--trials", type=int, default=4)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--budget-usd", type=float, default=50.0)
    parser.add_argument("--num-ctx", type=int, default=DEFAULT_OLLAMA_NUM_CTX)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "results" / "matrix")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".banglatau_cache")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Estimate episode counts and USD cost without calling external models",
    )
    parser.add_argument(
        "--execute-mock-smoke",
        action="store_true",
        help="Run checkpointed suite using mock/perfect + mock/user when --dry-run is set",
    )
    args = parser.parse_args(argv)

    if args.num_ctx < DEFAULT_OLLAMA_NUM_CTX:
        print(f"error: --num-ctx must be >= {DEFAULT_OLLAMA_NUM_CTX}", file=sys.stderr)
        return 2

    agents = [a.strip() for a in args.agents.split(",") if a.strip()]
    doms = (
        list_domains()
        if args.domains == "all"
        else [d.strip() for d in args.domains.split(",") if d.strip()]
    )
    conds = [c.strip() for c in args.conditions.split(",") if c.strip()]

    plan = estimate_matrix_plan(
        agents=agents,
        user=args.user,
        domains=doms,
        conditions=conds,
        trials=args.trials,
        limit=args.limit,
        num_ctx=args.num_ctx,
    )

    if args.dry_run:
        if args.execute_mock_smoke:
            smoke_res = run_suite(
                agent="mock/perfect",
                user="mock/user",
                trials=args.trials,
                domains=doms,
                conditions=conds,
                budget_usd=args.budget_usd,
                out_dir=args.out_dir,
                cache_dir=args.cache_dir,
                dry_run=True,
                limit=args.limit,
            )
            plan["mock_smoke"] = smoke_res
        print(json.dumps({"mode": "dry_run", "plan": plan}, ensure_ascii=False, indent=2))
        return 0

    import os

    os.environ["BANGLATAU_OLLAMA_NUM_CTX"] = str(args.num_ctx)
    checkpoint_file = args.out_dir / "matrix_checkpoint.json"
    args.out_dir.mkdir(parents=True, exist_ok=True)
    summaries: list[dict[str, Any]] = []
    remaining_budget = args.budget_usd

    for agent in agents:
        safe_ag = agent.replace("/", "-").replace(":", "-")
        ag_dir = args.out_dir / safe_ag
        summary = run_suite(
            agent=agent,
            user=args.user,
            trials=args.trials,
            domains=doms,
            conditions=conds,
            budget_usd=remaining_budget,
            out_dir=ag_dir,
            cache_dir=args.cache_dir,
            dry_run=False,
            limit=args.limit,
        )
        remaining_budget = max(0.0, round(remaining_budget - float(summary["cost_usd"]), 6))
        summaries.append({"agent": agent, **summary})
        checkpoint_file.write_text(
            json.dumps(
                {
                    "summaries": summaries,
                    "remaining_budget_usd": remaining_budget,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        if summary["aborted_on_budget"] or summary["aborted_on_daily_quota"]:
            break

    print(json.dumps({"mode": "executed", "summaries": summaries}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
