"""Run a genuine local Ollama baseline on a frozen taskset.

Example (zero API spend, local Ollama only)::

    BANGLATAU_OLLAMA_NUM_CTX=16384 uv run python scripts/run_taskset_baseline.py \
        --taskset v10.0-lite --domain mfs --condition C1 --limit 3 \
        --agent ollama/qwen3.5:9b --user ollama/qwen3.5:9b

The runner never fabricates scores: the emitted result JSON is produced by the
same episode runner used by ``banglatau run`` and is eligible for the
leaderboard only when ``dry_run`` is false and the real model calls succeed.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.defaults import DEFAULT_BUDGET_USD  # noqa: E402
from banglatau.runner import RunConfig, run_experiment, summarize_result  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--taskset", default="v10.0-lite", help="Frozen taskset version")
    parser.add_argument("--domain", default="mfs", help="Domain inside the taskset")
    parser.add_argument("--condition", default="C1", help="Condition id or alias")
    parser.add_argument("--agent", default="ollama/qwen3.5:9b")
    parser.add_argument("--user", default="ollama/qwen3.5:9b")
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--max-steps", type=int, default=10)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--budget", type=float, default=DEFAULT_BUDGET_USD)
    parser.add_argument("--out", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    domains_root = ROOT / "eval" / args.taskset / "domains"
    if not domains_root.is_dir():
        print(f"error: no domains directory for taskset {args.taskset!r}", file=sys.stderr)
        return 2

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_agent = args.agent.replace("/", "-").replace(":", "-")
    out = (
        Path(args.out)
        if args.out
        else ROOT
        / "results"
        / f"{stamp}_{args.taskset}_{args.domain}_{args.condition}_{safe_agent}.json"
    )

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
        taskset_version=args.taskset,
        domains_root=domains_root,
    )
    result = run_experiment(config, out=out)
    summary = summarize_result(result)
    summary["result_file"] = str(out)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
