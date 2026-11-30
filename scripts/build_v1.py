"""Build the v1.0 benchmark: one unique scenario per task, no language duplication.

1. Starts from ``main:domains/<domain>/tasks.jsonl`` and deduplicates by both
   normalized ``user.instructions`` and ``expected_actions`` (keeping the lowest ID).
2. Tops up each domain toward 60 unique scenarios using the existing generators,
   stopping at generator capacity if below 60 (never padding).
3. Assigns ``user.script`` (``bangla`` / ``mixed``), ``user.address_form``, and
   ``user.noise`` deterministically and balanced per domain.
4. Verifies 100% oracle replay on all tasks.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from banglatau.domains import load_domain  # noqa: E402
from banglatau.hashing import db_hash  # noqa: E402
from banglatau.oracle import execute_actions, replay  # noqa: E402
from banglatau.schema import ExpectedAction, Task, TaskUser  # noqa: E402
from banglatau.tasksets import normalize_instructions  # noqa: E402

import gen_bank_tasks  # noqa: E402
import gen_fcommerce_tasks  # noqa: E402
import gen_mfs_tasks  # noqa: E402
import gen_telecom_tasks  # noqa: E402
from taskgen import ADDRESS_FORMS, NOISE_LEVELS, Draft, persona_for  # noqa: E402

_GENERATORS = {
    "bank": gen_bank_tasks,
    "fcommerce": gen_fcommerce_tasks,
    "mfs": gen_mfs_tasks,
    "telecom": gen_telecom_tasks,
}
_TARGET_PER_DOMAIN = 60
_SCRIPTS = ("bangla", "mixed")


def _templates_for(mod: object) -> list[object]:
    tpls = getattr(mod, "TEMPLATES", None)
    if tpls is not None:
        return list(tpls)
    return [getattr(mod, k) for k in sorted(dir(mod)) if k.startswith("tpl_")]


def _actions_key(actions: list[dict[str, Any]]) -> str:
    return json.dumps(actions, sort_keys=True)


def main() -> int:
    for domain, mod in _GENERATORS.items():
        raw_text = subprocess.check_output(
            ["git", "show", f"main:domains/{domain}/tasks.jsonl"],
            cwd=ROOT,
            text=True,
        )
        main_rows = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
        max_num = max(int(r["id"].split("-")[1]) for r in main_rows)
        next_num = max_num + 1

        seen_inst: set[str] = set()
        seen_act: set[str] = set()
        base_items: list[dict[str, Any]] = []

        for r in sorted(main_rows, key=lambda x: x["id"]):
            ni = normalize_instructions(r["user"]["instructions"])
            ak = _actions_key(r["expected_actions"])
            if ni in seen_inst or (r["expected_actions"] and ak in seen_act):
                continue
            seen_inst.add(ni)
            if r["expected_actions"]:
                seen_act.add(ak)
            base_items.append(r)

        start_unique = len(base_items)

        # Top up toward _TARGET_PER_DOMAIN using existing generator templates
        tpls = _templates_for(mod)
        dom_for_exec = load_domain(domain)
        for i in range(60):
            if len(base_items) >= _TARGET_PER_DOMAIN:
                break
            for fn in tpls:
                if len(base_items) >= _TARGET_PER_DOMAIN:
                    break
                try:
                    draft: Draft = fn(i)  # type: ignore[operator]
                except Exception:
                    continue
                ni = normalize_instructions(draft.instructions)
                actions_dicts = [{"tool": t, "args": a} for t, a in draft.expected_actions]
                ak = _actions_key(actions_dicts)
                if ni in seen_inst or (actions_dicts and ak in seen_act):
                    continue

                task_id = f"{domain}-{next_num:04d}"
                stub = Task(
                    id=task_id,
                    domain=domain,
                    user=TaskUser(
                        persona=persona_for(next_num - 1),
                        address_form="tumi",
                        script="bangla",
                        noise="low",
                        instructions=draft.instructions,
                        known_info=draft.known_info,
                    ),
                    expected_actions=[
                        ExpectedAction(tool=t, args=a) for t, a in draft.expected_actions
                    ],
                    required_outputs=[],
                    forbidden_actions=draft.forbidden_actions,
                    final_db_hash="sha256:" + "0" * 64,
                    difficulty=draft.difficulty,  # type: ignore[arg-type]
                    notes=draft.notes,
                )
                db, tool_outputs, error = execute_actions(stub, dom_for_exec)
                if error is not None:
                    raise RuntimeError(f"{task_id}: replay failed: {error}")
                req_out = (
                    draft.required_outputs(tool_outputs)
                    if callable(draft.required_outputs)
                    else list(draft.required_outputs)
                )
                seen_inst.add(ni)
                if actions_dicts:
                    seen_act.add(ak)
                base_items.append(
                    {
                        "id": task_id,
                        "domain": domain,
                        "user": {
                            "persona": stub.user.persona,
                            "address_form": "tumi",
                            "script": "bangla",
                            "noise": "low",
                            "instructions": draft.instructions,
                            "known_info": draft.known_info,
                        },
                        "expected_actions": actions_dicts,
                        "required_outputs": req_out,
                        "forbidden_actions": draft.forbidden_actions,
                        "final_db_hash": db_hash(db),
                        "difficulty": draft.difficulty,
                        "notes": draft.notes,
                    }
                )
                next_num += 1

        # Deterministic, balanced assignment of script / address_form / noise
        final_tasks: list[Task] = []
        for idx, item in enumerate(base_items):
            item["user"]["script"] = _SCRIPTS[idx % len(_SCRIPTS)]
            item["user"]["address_form"] = ADDRESS_FORMS[idx % len(ADDRESS_FORMS)]
            item["user"]["noise"] = NOISE_LEVELS[
                (idx + idx // len(ADDRESS_FORMS)) % len(NOISE_LEVELS)
            ]
            final_tasks.append(Task.model_validate(item))

        out = ROOT / "domains" / domain / "tasks.jsonl"
        with out.open("w", encoding="utf-8") as fh:
            for t in final_tasks:
                fh.write(
                    json.dumps(t.model_dump(), ensure_ascii=False, separators=(",", ":")) + "\n"
                )

        dom_check = load_domain(domain)
        for t in final_tasks:
            res = replay(t, dom_check)
            if not res.ok:
                raise RuntimeError(f"{t.id}: post-check failed: {res.error}")

        print(
            f"{domain:10s}: main_unique={start_unique} -> final={len(final_tasks)} | "
            f"script={dict(Counter(t.user.script for t in final_tasks))} | "
            f"addr={dict(Counter(t.user.address_form for t in final_tasks))} | "
            f"noise={dict(Counter(t.user.noise for t in final_tasks))} | "
            f"diff={dict(Counter(t.difficulty for t in final_tasks))}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
