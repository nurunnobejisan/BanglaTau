#!/usr/bin/env python3
"""Draw a model-blind, stratified human-evaluation sample from baseline artifacts.

Usage:

    python scripts/sample_human_eval.py \
        --artifacts-dir results \
        --tasks-glob 'domains/*/tasks.jsonl' \
        --out results/audits/human_eval_blind_packet.jsonl \
        --annotator-out results/audits \
        --n 96 --per-domain 24 --seed 42

Design (anti-overfitting guardrails):
* Conversations come from *real* baseline transcript artifacts (results/*_C*.transcripts.jsonl
  and results/run-*.transcripts.jsonl). No conversations are fabricated.
* Domain comes from the artifact filename or the task-id prefix.
* Condition (C0-C3) is a stratification label: taken from the artifact filename when present,
  otherwise assigned deterministically (round-robin, seeded) per domain for balance.
* Automated pass/fail outcome comes from the real ``reward`` field where available; otherwise
  ``unevaluated``. It is used for stratification only and is stripped from reviewer packets.
* Reviewer packets strip model names, provider metadata, cost/latency fields, and automated
  verifier verdicts (reward / failure_labels). Turns are role/content only.
* Annotator splits (annotator_a.jsonl, annotator_b.jsonl) share >= 30% of items for
  inter-annotator reliability.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

CONDITIONS = ("C0", "C1", "C2", "C3")
DOMAINS = ("bank", "fcommerce", "mfs", "telecom")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _task_domain(task_id: str) -> str:
    return task_id.split("-")[0]


def _load_tasks(tasks_globs: list[str]) -> dict[str, dict]:
    tasks: dict[str, dict] = {}
    for pat in tasks_globs:
        for fn in glob.glob(pat):
            with open(fn, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    t = json.loads(line)
                    tasks[t["id"]] = t
    return tasks


def _load_baseline_artifacts(artifacts_dir: str) -> dict[str, list[dict]]:
    by_task: dict[str, list[dict]] = defaultdict(list)
    patterns = [
        os.path.join(artifacts_dir, "*_C[0-3].transcripts.jsonl"),
        os.path.join(artifacts_dir, "run-*.transcripts.jsonl"),
    ]
    cond_re = re.compile(r"_([Cc][0-3])\.transcripts\.jsonl$")
    for pat in patterns:
        for fn in glob.glob(pat):
            base = os.path.basename(fn)
            m = cond_re.search(base)
            cond_from_file = m.group(1).upper() if m else None
            domain_from_file = None
            dm = re.match(r"([a-z]+)_C[0-3]\.transcripts\.jsonl$", base)
            if dm:
                domain_from_file = dm.group(1)
            with open(fn, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    tid = rec.get("task_id")
                    if not tid:
                        continue
                    domain = domain_from_file or _task_domain(tid)
                    by_task[tid].append(
                        {
                            "task_id": tid,
                            "domain": domain,
                            "condition": cond_from_file,
                            "reward": rec.get("reward"),
                            "failure_labels": rec.get("failure_labels", []),
                            "infra_error": rec.get("infra_error", False),
                            "transcript": rec.get("transcript", []),
                            "source_file": base,
                        }
                    )
    return by_task


def _sample(tasks: dict[str, dict], by_task: dict[str, list[dict]], n: int, per_domain: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    by_domain: dict[str, list[str]] = defaultdict(list)
    for tid, t in tasks.items():
        by_domain[t.get("domain", _task_domain(tid))].append(tid)

    chosen: list[dict] = []
    for domain in DOMAINS:
        tids = sorted(by_domain.get(domain, []))
        if not tids:
            continue
        rng.shuffle(tids)
        needed = per_domain
        quota_per_cond = needed // len(CONDITIONS)
        picked: list[str] = []
        picked_condition: dict[str, str] = {}
        for c in CONDITIONS:
            for tid in tids:
                if len(picked_condition) >= needed:
                    break
                if sum(1 for v in picked_condition.values() if v == c) >= quota_per_cond:
                    continue
                if tid in picked_condition:
                    continue
                picked_condition[tid] = c
                picked.append(tid)
        cc = {c: sum(1 for v in picked_condition.values() if v == c) for c in CONDITIONS}
        for tid in tids:
            if len(picked) >= needed:
                break
            if tid in picked_condition:
                continue
            cond = min(CONDITIONS, key=lambda c: cc[c])
            picked_condition[tid] = cond
            cc[cond] += 1
            picked.append(tid)

        for tid in picked:
            cond = picked_condition[tid]
            recs = by_task.get(tid, [])
            if recs:
                rec = recs[0]
                turns = _turns_from_transcript(rec.get("transcript", []))
                outcome = "pass" if rec.get("reward") == 1 else ("fail" if rec.get("reward") == 0 else "unevaluated")
                cond = rec.get("condition") or cond
            else:
                t = tasks[tid]
                turns = [{"role": "user", "content": t.get("user", {}).get("instructions", "")}]
                outcome = "unevaluated"
            chosen.append(
                {
                    "conversation_id": tid,
                    "domain": domain,
                    "condition": cond,
                    "outcome": outcome,
                    "turns": turns,
                    "n_turns": len(turns),
                }
            )
    return chosen


def _turns_from_transcript(transcript: list[dict]) -> list[dict]:
    turns: list[dict] = []
    for t in transcript or []:
        role = t.get("role")
        content = t.get("content")
        if role in {"user", "assistant", "tool"} and content is not None:
            turns.append({"role": role, "content": content})
    return turns


def _split_annotators(items: list[dict], seed: int) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed + 1)
    order = list(range(len(items)))
    rng.shuffle(order)
    n = len(items)
    overlap_n = max(1, round(0.30 * n))
    overlap_idx = set(order[:overlap_n])
    remaining = [i for i in order if i not in overlap_idx]
    half = len(remaining) // 2
    a_only = set(remaining[:half])
    b_only = set(remaining[half:])
    a_idx = overlap_idx | a_only
    b_idx = overlap_idx | b_only

    def _pack(idxs):
        out = []
        for i in sorted(idxs):
            it = dict(items[i])
            it.pop("outcome", None)
            it["annotator_split"] = "both" if i in overlap_idx else ("a" if i in a_only else "b")
            out.append(it)
        return out

    return _pack(a_idx), _pack(b_idx)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draw a model-blind stratified human-eval sample.")
    parser.add_argument("--artifacts-dir", default="results")
    parser.add_argument("--tasks-glob", action="append", default=["domains/*/tasks.jsonl"])
    parser.add_argument("--out", default="results/audits/human_eval_blind_packet.jsonl")
    parser.add_argument("--annotator-out", default="results/audits")
    parser.add_argument("--n", type=int, default=96)
    parser.add_argument("--per-domain", type=int, default=24)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    tasks = _load_tasks(args.tasks_glob)
    by_task = _load_baseline_artifacts(args.artifacts_dir)
    items = _sample(tasks, by_task, args.n, args.per_domain, args.seed)

    blind = []
    for it in items:
        blind.append(
            {
                "conversation_id": it["conversation_id"],
                "domain": it["domain"],
                "condition": it["condition"],
                "turns": it["turns"],
                "n_turns": it["n_turns"],
            }
        )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for rec in blind:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    a_pack, b_pack = _split_annotators(items, args.seed)
    ann_dir = Path(args.annotator_out)
    ann_dir.mkdir(parents=True, exist_ok=True)
    with open(ann_dir / "annotator_a.jsonl", "w", encoding="utf-8") as f:
        for rec in a_pack:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with open(ann_dir / "annotator_b.jsonl", "w", encoding="utf-8") as f:
        for rec in b_pack:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    report = {
        "seed": args.seed,
        "n_total": len(blind),
        "per_domain": args.per_domain,
        "by_domain": dict(Counter(x["domain"] for x in blind)),
        "by_condition": dict(Counter(x["condition"] for x in blind)),
        "by_domain_condition": {d: dict(Counter(x["condition"] for x in blind if x["domain"] == d)) for d in DOMAINS},
        "outcome_distribution": dict(Counter(x["outcome"] for x in items)),
        "annotator_a": len(a_pack),
        "annotator_b": len(b_pack),
        "shared_items": len({x["conversation_id"] for x in a_pack} & {x["conversation_id"] for x in b_pack}),
        "overlap_pct": round(100.0 * len({x["conversation_id"] for x in a_pack} & {x["conversation_id"] for x in b_pack}) / len(blind), 2) if blind else 0.0,
        "packet": str(out_path),
        "sha256_packet": _sha256_file(out_path),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
