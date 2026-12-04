#!/usr/bin/env python3
"""Export stratified pilot trajectories for human audit (no labels filled).

Usage:
  uv run python scripts/export_pilot_audit.py \
    --inputs results/runs/pilot_mfs_C0_full_t1_qwen3.5-9b.json results/runs/pilot_mfs_C2_full_t1_qwen3.5-9b.json \
    --out results/audits/pilot_mfs_human_audit.jsonl --n 20
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    rows = []
    for p in args.inputs:
        r = json.loads(Path(p).read_text(encoding="utf-8"))
        cond = r.get("condition")
        domain = r.get("aggregate", {}).get("domain") or r.get("domain")
        for tid, trials in (r.get("tasks") or {}).items():
            for i, t in enumerate(trials):
                rows.append(
                    {
                        "source_file": p,
                        "domain": domain,
                        "condition": cond,
                        "task_id": tid,
                        "trial": i,
                        "reward": t.get("reward"),
                        "outcome_bucket": (t.get("detail") or {}).get("outcome_bucket"),
                        "failure_labels": t.get("failure_labels"),
                        "infra_error_reason": (t.get("detail") or {}).get("infra_error_reason"),
                        "tool_calls": (t.get("detail") or {}).get("tool_call_specs")
                        or (t.get("detail") or {}).get("tool_calls"),
                        "n_turns": (t.get("detail") or {}).get("n_turns"),
                        # Human reviewer fills these:
                        "human_review": {
                            "simulator_naturalness": None,
                            "banglish_realism": None,
                            "judge_fairness": None,
                            "notes": "",
                        },
                    }
                )
    # stratify by condition then outcome bucket
    random.Random(args.seed).shuffle(rows)
    by_key: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        key = (str(row["condition"]), str(row["outcome_bucket"]))
        by_key.setdefault(key, []).append(row)
    selected: list[dict] = []
    keys = sorted(by_key)
    # round-robin across strata
    while len(selected) < min(args.n, len(rows)) and keys:
        next_keys = []
        for k in keys:
            if by_key[k] and len(selected) < args.n:
                selected.append(by_key[k].pop(0))
            if by_key[k]:
                next_keys.append(k)
        keys = next_keys
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for row in selected:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(selected)} rows to {out}")
    print("by condition:", dict(Counter(r["condition"] for r in selected)))
    print("by outcome_bucket:", dict(Counter(str(r["outcome_bucket"]) for r in selected)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
