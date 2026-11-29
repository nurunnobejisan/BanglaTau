"""Select 20 scenarios per domain and expand each into 4 paired conditions
(``english``, ``bangla``, ``banglish``, ``mixed``) = 80 tasks/domain (320 total).

* Maximizes tool/template and difficulty coverage while preferring scenarios
  that already exist in 2–3 languages.
* Derives ``user.address_form`` and ``user.noise`` from ``scenario_id`` so the
  4 tasks in a scenario differ only in ``id`` and ``user.script``.
* Keeps existing task IDs for retained tasks, never renumbers, and assigns
  new tasks the next free ID above the previous max.
* Verifies 100% oracle replay on all 320 tasks.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from banglatau.domains import load_domain  # noqa: E402
from banglatau.oracle import replay  # noqa: E402
from banglatau.schema import Task, TaskUser  # noqa: E402
from banglatau.tasksets import normalize_instructions  # noqa: E402

from taskgen import ADDRESS_FORMS, NOISE_LEVELS, persona_for  # noqa: E402

_CONDITIONS = ("english", "bangla", "banglish", "mixed")
_SCENARIOS_PER_DOMAIN = 20


def _scenario_key(raw: dict[str, Any]) -> tuple[str, str]:
    norm_inst = normalize_instructions(raw["user"]["instructions"])
    actions_key = json.dumps(raw["expected_actions"], sort_keys=True)
    return (norm_inst, actions_key)


def _tool_sig(raw: dict[str, Any]) -> tuple[str, tuple[str, ...]]:
    return (raw["difficulty"], tuple(a["tool"] for a in raw["expected_actions"]))


def _select_20_scenarios(
    grouped: dict[tuple[str, str], list[dict[str, Any]]],
) -> list[list[dict[str, Any]]]:
    """Greedily pick 20 scenarios maximizing tool/difficulty diversity & multi-lang count."""
    candidates = list(grouped.values())
    # Sort deterministically: more existing languages first, then lowest task ID
    candidates.sort(key=lambda grp: (-len({g["user"]["script"] for g in grp}), grp[0]["id"]))

    chosen: list[list[dict[str, Any]]] = []
    seen_sigs: set[tuple[str, tuple[str, ...]]] = set()
    used_indices: set[int] = set()

    # Pass 1: one representative per distinct (difficulty, tool_sequence)
    for idx, grp in enumerate(candidates):
        if len(chosen) >= _SCENARIOS_PER_DOMAIN:
            break
        sig = _tool_sig(grp[0])
        if sig not in seen_sigs:
            seen_sigs.add(sig)
            chosen.append(grp)
            used_indices.add(idx)

    # Pass 2: balance difficulty (try to include all remaining refusal/hard first, then easy)
    for target_diff in ("refusal", "hard", "easy"):
        for idx, grp in enumerate(candidates):
            if len(chosen) >= _SCENARIOS_PER_DOMAIN:
                break
            if idx in used_indices:
                continue
            if grp[0]["difficulty"] == target_diff:
                chosen.append(grp)
                used_indices.add(idx)

    return chosen[:_SCENARIOS_PER_DOMAIN]


def main() -> int:
    for domain in ("bank", "fcommerce", "mfs", "telecom"):
        path = ROOT / "domains" / domain / "tasks.jsonl"
        raw_rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

        max_num = max(int(r["id"].split("-")[1]) for r in raw_rows)
        next_num = max_num + 1

        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in raw_rows:
            grouped[_scenario_key(r)].append(r)

        selected = _select_20_scenarios(grouped)
        assert len(selected) == _SCENARIOS_PER_DOMAIN, f"{domain}: only {len(selected)} scenarios"

        paired_tasks: list[Task] = []
        diff_counts: dict[str, int] = defaultdict(int)
        tool_set: set[str] = set()

        for s_idx, grp in enumerate(selected, start=1):
            scenario_id = f"{domain}-s{s_idx:03d}"
            by_script = {r["user"]["script"]: r for r in grp}
            # Canonical base from lowest-ID task in group
            base = min(grp, key=lambda r: r["id"])
            form = ADDRESS_FORMS[(s_idx - 1) % len(ADDRESS_FORMS)]
            noise = NOISE_LEVELS[((s_idx - 1) // len(ADDRESS_FORMS)) % len(NOISE_LEVELS)]
            persona = persona_for(s_idx - 1)

            diff_counts[base["difficulty"]] += 1
            for a in base["expected_actions"]:
                tool_set.add(a["tool"])

            for script in _CONDITIONS:
                existing = by_script.get(script)
                if existing is not None:
                    task_id = existing["id"]
                else:
                    task_id = f"{domain}-{next_num:04d}"
                    next_num += 1

                task = Task(
                    id=task_id,
                    scenario_id=scenario_id,
                    domain=domain,
                    user=TaskUser(
                        persona=persona,
                        address_form=form,  # type: ignore[arg-type]
                        script=script,  # type: ignore[arg-type]
                        noise=noise,  # type: ignore[arg-type]
                        instructions=base["user"]["instructions"],
                        known_info=base["user"]["known_info"],
                    ),
                    expected_actions=base["expected_actions"],
                    required_outputs=base["required_outputs"],
                    forbidden_actions=base["forbidden_actions"],
                    final_db_hash=base["final_db_hash"],
                    difficulty=base["difficulty"],
                    notes=base.get("notes", ""),
                )
                paired_tasks.append(task)

        with path.open("w", encoding="utf-8") as fh:
            for t in paired_tasks:
                fh.write(json.dumps(t.model_dump(), ensure_ascii=False, separators=(",", ":")) + "\n")

        dom = load_domain(domain)
        for task in paired_tasks:
            res = replay(task, dom)
            if not res.ok:
                raise RuntimeError(f"{task.id} ({task.scenario_id}): oracle failed: {res.error}")

        print(
            f"{domain:10s}: scenarios={len(selected)}, tasks={len(paired_tasks)}, "
            f"tools={len(tool_set)}, diff={dict(diff_counts)}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
