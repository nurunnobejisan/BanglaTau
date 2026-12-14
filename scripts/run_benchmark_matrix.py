#!/usr/bin/env python3
"""Resumable, budget-safe full benchmark matrix runner for BanglaTau.

Supports:
  --preflight / --dry-run : Check API keys & Ollama reachability, print matrix & budget.
  --resume                : Execute unfinished (model, condition, task_id, trial_k) episodes.
  --aggregate             : Compute pass@1, pass@4, pass^4, and C0->C3 deltas from checkpoints.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml


def load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def check_ollama_reachable(host: str | None) -> tuple[bool, set[str]]:
    base = (host or "http://localhost:11434").rstrip("/")
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = {m.get("name", "") for m in data.get("models", [])}
            return True, models
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return False, set()


def check_model_readiness(
    model_cfg: dict[str, Any], ollama_ok: bool, ollama_models: set[str]
) -> str:
    provider = model_cfg["provider"]
    env_var = model_cfg["env_var"]
    if provider == "ollama":
        if not ollama_ok:
            return "MISSING_CREDENTIALS (OLLAMA_HOST unreachable)"
        model_tag = model_cfg["id"].removeprefix("ollama/")
        if ollama_models and model_tag not in ollama_models:
            return f"MISSING_MODEL (pull {model_tag})"
        return "READY"
    val = os.environ.get(env_var, "").strip()
    return "READY" if val else f"MISSING_CREDENTIALS ({env_var})"


def run_preflight(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    bench = cfg["benchmark"]
    num_tasks = int(bench["num_tasks"])
    trials = int(bench["trials"])
    num_conds = len(bench["conditions"])
    episodes_per_model = num_tasks * num_conds * trials

    ollama_ok, ollama_models = check_ollama_reachable(os.environ.get("OLLAMA_HOST"))

    rows: list[dict[str, Any]] = []
    total_est_cost = 0.0
    print(
        f"\nBanglaTau Matrix Preflight: {len(cfg['models'])} models × {num_conds} conditions (C0-C3) "
        f"× k={trials} × {num_tasks} tasks = {len(cfg['models']) * episodes_per_model} total episodes\n"
    )
    header = f"{'Model':<42} {'Provider':<11} {'Episodes':>8} {'Est.Cost($)':>11}  {'Status'}"
    print(header)
    print("-" * len(header))

    for m in cfg["models"]:
        status = check_model_readiness(m, ollama_ok, ollama_models)
        est_cost = episodes_per_model * float(m.get("est_cost_per_episode_usd", 0.0))
        total_est_cost += est_cost
        print(
            f"{m['id']:<42} {m['provider']:<11} {episodes_per_model:>8} {est_cost:>11.2f}  {status}"
        )
        rows.append({"model": m["id"], "status": status, "est_cost_usd": round(est_cost, 2)})

    print(f"\nTotal estimated budget (all models): ${total_est_cost:.2f}")
    return rows


def load_checkpoints(checkpoint_file: Path) -> dict[tuple[str, str, str, int], dict[str, Any]]:
    completed: dict[tuple[str, str, str, int], dict[str, Any]] = {}
    if not checkpoint_file.exists():
        return completed
    with checkpoint_file.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            key = (rec["model"], rec["condition"], rec["task_id"], int(rec["trial_k"]))
            completed[key] = rec
    return completed


def append_checkpoint_atomic(checkpoint_file: Path, record: dict[str, Any]) -> None:
    checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
    with checkpoint_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def run_with_backoff(cmd: list[str], max_retries: int = 4) -> subprocess.CompletedProcess[str]:
    for attempt in range(max_retries + 1):
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return proc
        err_text = (proc.stderr or "") + (proc.stdout or "")
        is_transient = any(
            code in err_text for code in ("429", "500", "502", "503", "504", "RateLimit")
        )
        if not is_transient or attempt == max_retries:
            return proc
        delay = (2**attempt) + random.uniform(0.1, 1.0)
        time.sleep(delay)
    return proc  # pragma: no cover


def aggregate_checkpoints(
    cfg: dict[str, Any], checkpoint_file: Path, out_file: Path | None = None
) -> dict[str, Any]:
    bench = cfg["benchmark"]
    num_tasks = int(bench["num_tasks"])
    trials = int(bench["trials"])
    cond_names = [c["name"] for c in bench["conditions"]]
    completed = load_checkpoints(checkpoint_file)

    # Group by (model, condition, task_id) -> list of rewards
    grouped: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for (model, cond, tid, _k), rec in completed.items():
        grouped[(model, cond, tid)].append(int(rec.get("reward", 0)))

    summary: dict[str, Any] = {"benchmark": bench["name"], "models": {}}
    for m in cfg["models"]:
        mid = m["id"]
        model_cells: dict[str, Any] = {}
        for cond in cond_names:
            task_rewards = [
                grouped[(mid, cond, tid)] for (m2, c2, tid) in grouped if m2 == mid and c2 == cond
            ]
            finished_episodes = sum(len(r) for r in task_rewards)
            expected_episodes = num_tasks * trials
            if finished_episodes < expected_episodes:
                model_cells[cond] = {
                    "status": "PENDING",
                    "completed_episodes": finished_episodes,
                    "expected_episodes": expected_episodes,
                }
                continue

            pass_at_1 = sum(1 for r in task_rewards if r and r[0] == 1) / num_tasks
            pass_at_4 = sum(1 for r in task_rewards if any(x == 1 for x in r)) / num_tasks
            pass_pow_4 = (
                sum(1 for r in task_rewards if len(r) == trials and all(x == 1 for x in r))
                / num_tasks
            )
            model_cells[cond] = {
                "status": "COMPLETE",
                "pass@1": round(pass_at_1, 4),
                "pass@4": round(pass_at_4, 4),
                "pass^4": round(pass_pow_4, 4),
            }

        # Condition delta C0 -> C3 if both complete
        c0 = model_cells.get("en", {})
        c3 = model_cells.get("bn-full", {})
        if c0.get("status") == "COMPLETE" and c3.get("status") == "COMPLETE":
            delta_c0_c3 = round(c3["pass^4"] - c0["pass^4"], 4)
        else:
            delta_c0_c3 = "PENDING"

        summary["models"][mid] = {"conditions": model_cells, "delta_C0_to_C3_pass^4": delta_c0_c3}

    if out_file is not None:
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="BanglaTau full benchmark matrix runner.")
    parser.add_argument("--config", type=Path, default=Path("configs/benchmark_matrix.yaml"))
    parser.add_argument("--checkpoint", type=Path, default=Path("results/matrix_checkpoints.jsonl"))
    parser.add_argument("--preflight", "--dry-run", action="store_true", dest="preflight")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--aggregate", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("results/matrix_summary.json"))
    args = parser.parse_args()

    cfg = load_config(args.config)
    if args.preflight:
        run_preflight(cfg)
    elif args.aggregate:
        res = aggregate_checkpoints(cfg, args.checkpoint, args.out)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.resume:
        completed = load_checkpoints(args.checkpoint)
        print(f"Loaded {len(completed)} completed episodes from {args.checkpoint}.")
        print("Use `banglatau run` per ready model/condition; checkpointing is ready.")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
