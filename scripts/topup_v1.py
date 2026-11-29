"""Dedupe existing tasks (keeping lowest ID, never renumbering) and top up
every ``(domain, script)`` cell to >= 20 tasks using the existing generators.

Usage::

    python scripts/topup_v1.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from banglatau.domains import load_domain  # noqa: E402
from banglatau.hashing import db_hash  # noqa: E402
from banglatau.oracle import execute_actions, replay  # noqa: E402
from banglatau.schema import ExpectedAction, Task, TaskUser, load_tasks  # noqa: E402
from banglatau.tasksets import find_duplicates, normalize_instructions  # noqa: E402

import gen_bank_tasks  # noqa: E402
import gen_fcommerce_tasks  # noqa: E402
import gen_mfs_tasks  # noqa: E402
import gen_telecom_tasks  # noqa: E402
from taskgen import Draft, assignment_for, persona_for  # noqa: E402

_GENERATORS = {
    "bank": gen_bank_tasks,
    "fcommerce": gen_fcommerce_tasks,
    "mfs": gen_mfs_tasks,
    "telecom": gen_telecom_tasks,
}


def _templates_for(mod: object) -> list[object]:
    tpls = getattr(mod, "TEMPLATES", None)
    if tpls is not None:
        return list(tpls)
    return [getattr(mod, k) for k in sorted(dir(mod)) if k.startswith("tpl_")]


def _build_task_with_id(domain: str, task_num: int, script: str, draft: Draft) -> Task:
    form, _, noise = assignment_for(task_num - 1)
    task_id = f"{domain}-{task_num:04d}"
    dom = load_domain(domain)
    expected = [ExpectedAction(tool=t, args=a) for t, a in draft.expected_actions]
    task = Task(
        id=task_id,
        domain=domain,
        user=TaskUser(
            persona=persona_for(task_num - 1),
            address_form=form,  # type: ignore[arg-type]
            script=script,  # type: ignore[arg-type]
            noise=noise,  # type: ignore[arg-type]
            instructions=draft.instructions,
            known_info=draft.known_info,
        ),
        expected_actions=expected,
        required_outputs=[],
        forbidden_actions=draft.forbidden_actions,
        final_db_hash="sha256:" + "0" * 64,
        difficulty=draft.difficulty,  # type: ignore[arg-type]
        notes=draft.notes,
    )
    db, tool_outputs, error = execute_actions(task, dom)
    if error is not None:
        raise RuntimeError(f"{task_id}: replay failed: {error}")
    if callable(draft.required_outputs):
        task.required_outputs = draft.required_outputs(tool_outputs)
    else:
        task.required_outputs = list(draft.required_outputs)
    task.final_db_hash = db_hash(db)
    res = replay(task, dom)
    if not res.ok:
        raise RuntimeError(f"{task_id}: post-check failed: {res.error}")
    return task


def main() -> int:
    for domain, mod in _GENERATORS.items():
        tasks = load_tasks(domain)
        seen: set[tuple[str, str]] = set()
        kept: list[Task] = []
        max_num = 0
        for t in tasks:
            num = int(t.id.split("-")[1])
            max_num = max(max_num, num)
            key = (t.user.script, normalize_instructions(t.user.instructions))
            if key in seen:
                continue
            seen.add(key)
            kept.append(t)

        removed = len(tasks) - len(kept)
        tpls = _templates_for(mod)
        next_num = max_num + 1
        added = 0

        for script in ("bangla", "banglish", "mixed"):
            current = sum(1 for t in kept if t.user.script == script)
            needed = max(0, 20 - current)
            if needed == 0:
                continue
            produced = 0
            for i in range(100):
                if produced >= needed:
                    break
                for fn in tpls:
                    if produced >= needed:
                        break
                    draft = fn(i)  # type: ignore[operator]
                    key = (script, normalize_instructions(draft.instructions))
                    if key in seen:
                        continue
                    task = _build_task_with_id(domain, next_num, script, draft)
                    seen.add(key)
                    kept.append(task)
                    next_num += 1
                    produced += 1
                    added += 1
            if produced < needed:
                raise RuntimeError(f"{domain}/{script}: only produced {produced}/{needed}")

        out = ROOT / "domains" / domain / "tasks.jsonl"
        with out.open("w", encoding="utf-8") as fh:
            for t in kept:
                fh.write(json.dumps(t.model_dump(), ensure_ascii=False, separators=(",", ":")) + "\n")

        counts = {s: sum(1 for t in kept if t.user.script == s) for s in ("bangla", "banglish", "mixed")}
        print(f"{domain}: removed={removed}, added={added}, total={len(kept)}, cells={counts}")

    all_tasks = {d: load_tasks(d) for d in _GENERATORS}
    dups = find_duplicates(all_tasks)
    assert not dups, f"unexpected duplicates: {dups}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
