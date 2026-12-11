"""Build a deterministic, stratified pilot sample from the frozen v1.0 core.

The pilot is not a leaderboard run. It exists to exercise the simulator,
scoring, and logging pipeline on a small number of tasks before freezing
``v1.1``. Selection is deterministic: tasks are grouped by
``(difficulty, script, address_form)``, and the script round-robins across
groups so that easy, hard, refusal, Bangla, and mixed tasks are represented.

Example:

    uv run python scripts/build_pilot_sample.py --per-domain 4
    uv run banglatau run-suite --agent ollama/qwen3.5:9b \\
        --user ollama/qwen3.5:9b --conditions C0,C1,C2,C3 --trials 1 \\
        --task-ids-file eval/pilot/task_ids.json --out-dir results/pilot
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

from banglatau.defaults import LAUNCH_DOMAINS  # noqa: E402
from banglatau.domains import load_domain  # noqa: E402

DEFAULT_OUT_DIR = ROOT / "eval" / "pilot"


def _strata(tasks: list[Any]) -> dict[tuple[str, str, str], list[Any]]:
    groups: dict[tuple[str, str, str], list[Any]] = {}
    for task in tasks:
        key = (task.difficulty, task.user.script, task.user.address_form)
        groups.setdefault(key, []).append(task)
    return {key: sorted(items, key=lambda task: task.id) for key, items in sorted(groups.items())}


def _take(bucket: list[Any]) -> str | None:
    return bucket.pop(0).id if bucket else None


def select(per_domain: int) -> dict[str, list[str]]:
    """Pick a sample that covers easy, hard, and refusal tasks first.

    Within each difficulty tier the script/address-form strata are visited in
    round-robin order, so Bangla, mixed, ``tui``, ``tumi``, and ``apni`` are
    all represented when the tier has enough tasks.
    """
    if per_domain < 1:
        raise ValueError("per_domain must be >= 1")
    selected: dict[str, list[str]] = {}
    for domain_name in LAUNCH_DOMAINS:
        domain = load_domain(domain_name)
        groups = _strata(domain.tasks)
        by_difficulty: dict[str, list[list[Any]]] = {}
        for (difficulty, _script, _form), bucket in groups.items():
            by_difficulty.setdefault(difficulty, []).append(bucket)

        # Order tiers so refusal is not starved by larger easy/hard tiers. One
        # task is taken per tier per round; the stratum cursor rotates so the
        # sample does not collapse onto the first script/address-form bucket.
        tier_order = ["easy", "hard", "refusal"]
        tier_order.extend(sorted(set(by_difficulty) - set(tier_order)))
        cursors = dict.fromkeys(tier_order, 0)
        picked: list[str] = []
        budget = min(per_domain, len(domain.tasks))
        while len(picked) < budget:
            progressed = False
            for tier in tier_order:
                buckets = by_difficulty.get(tier, [])
                for _ in range(len(buckets)):
                    cursor = cursors[tier] % len(buckets)
                    cursors[tier] += 1
                    task_id = _take(buckets[cursor])
                    if task_id is not None:
                        picked.append(task_id)
                        progressed = True
                        break
                if len(picked) >= budget:
                    break
            if not progressed:
                break
        selected[domain_name] = picked
    return selected


def build(out_dir: Path = DEFAULT_OUT_DIR, *, per_domain: int = 4) -> dict[str, Any]:
    selected = select(per_domain)
    out_dir.mkdir(parents=True, exist_ok=True)
    ids_path = out_dir / "task_ids.json"
    detail_path = out_dir / "selection.json"
    ids_path.write_text(json.dumps(selected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    detail: dict[str, list[dict[str, str]]] = {}
    for domain_name, ids in selected.items():
        domain = load_domain(domain_name)
        by_id = {task.id: task for task in domain.tasks}
        detail[domain_name] = [
            {
                "task_id": task_id,
                "difficulty": by_id[task_id].difficulty,
                "script": by_id[task_id].user.script,
                "address_form": by_id[task_id].user.address_form,
            }
            for task_id in ids
        ]
    detail_path.write_text(json.dumps(detail, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "per_domain": per_domain,
        "tasks": sum(len(ids) for ids in selected.values()),
        "domains": len(selected),
        "task_ids": str(ids_path),
        "selection": str(detail_path),
        "selected": selected,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--per-domain", type=int, default=4)
    args = parser.parse_args(argv)
    result = build(args.out_dir, per_domain=args.per_domain)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
