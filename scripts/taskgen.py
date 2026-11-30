"""Shared task-authoring helpers for BanglaTau's task generators.

A task generator declares *drafts* (persona, private goal, expected actions,
required outputs, forbidden actions, difficulty).  This module then:

1. cycles through address forms (তুই / তুমি / আপনি) and scripts
   (Bangla / Banglish / mixed) so coverage is balanced, and
2. replays every draft against the domain database with the real tools to
   compute ``final_db_hash`` — a draft that cannot be replayed fails loudly
   here, so every generated task is solvable by construction.

Run:  ``python scripts/gen_mfs_tasks.py``
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.domains import load_domain  # noqa: E402
from banglatau.hashing import db_hash  # noqa: E402
from banglatau.oracle import execute_actions, replay  # noqa: E402
from banglatau.schema import ExpectedAction, Task, TaskUser  # noqa: E402

# --------------------------------------------------------------------------- #
# Persona bank (all synthetic)
# --------------------------------------------------------------------------- #
NAMES = [
    "Rahim Uddin",
    "Fatema Khatun",
    "Kamrul Hasan",
    "Nasrin Akter",
    "Jahangir Alam",
    "Shirin Sultana",
    "Mamun Miah",
    "Rokeya Begum",
    "Tanvir Ahmed",
    "Ajmol Hossain",
    "Marium Chowdhury",
    "Abdul Malek",
    "Sabina Yeasmin",
    "Imran Kabir",
    "Tasnim Jahan",
    "Selim Reza",
    "Anika Rahman",
    "Bashir Ahmed",
    "Rupali Das",
    "Faruk Hossain",
]

OCCUPATIONS = [
    "shop owner",
    "garment supervisor",
    "school teacher",
    "small-business trader",
    "nursing assistant",
    "freelance designer",
    "rice mill accountant",
    "private tutor",
    "rickshaw-van contractor",
    "boutique manager",
    "electrician",
    "government clerk",
    "pharmacy assistant",
    "produce wholesaler",
    "call-centre agent",
]

CITIES = [
    "Bogura",
    "Cumilla",
    "Narsingdi",
    "Jashore",
    "Sylhet",
    "Dhaka",
    "Rangpur",
    "Barishal",
    "Khulna",
    "Mymensingh",
    "Tangail",
    "Feni",
    "Dinajpur",
    "Chattogram",
    "Kushtia",
]

TEMPERAMENTS = [
    "low patience",
    "polite but in a hurry",
    "chatty and easily distracted",
    "slightly annoyed about a previous incident",
    "calm and precise",
    "confused by apps, prefers plain instructions",
    "price-conscious, asks twice about fees",
    "worried about fraud",
    "first-time user of this service",
    "does not trust chatbots",
]

ADDRESS_FORMS = ["tui", "tumi", "apni"]
SCRIPTS = ["bangla", "banglish", "mixed"]
NOISE_LEVELS = ["low", "med", "high"]

ResultFn = Callable[[list[dict[str, Any]]], list[str]]


@dataclass
class Draft:
    """A task before hashing."""

    instructions: str
    known_info: dict[str, str]
    expected_actions: list[tuple[str, dict[str, Any]]]
    # Either a static list of required-output needles, or a function of the
    # replayed tool outputs that returns them (for values like ticket ids).
    required_outputs: list[str] | ResultFn
    forbidden_actions: list[str] = field(default_factory=list)
    difficulty: str = "easy"
    notes: str = ""


def persona_for(i: int) -> str:
    name = NAMES[i % len(NAMES)]
    age = 22 + (i * 7) % 41
    occ = OCCUPATIONS[i % len(OCCUPATIONS)]
    city = CITIES[i % len(CITIES)]
    temp = TEMPERAMENTS[(i // 2) % len(TEMPERAMENTS)]
    return f"{name}, {age}, {occ} in {city}, {temp}"


def assignment_for(i: int) -> tuple[str, str, str]:
    """(address_form, script, noise) with balanced coverage across tasks.

    address form cycles every task; script cycles every 3 tasks so each script
    block contains all three address forms; noise cycles every 5 tasks.
    """
    form = ADDRESS_FORMS[i % len(ADDRESS_FORMS)]
    script = SCRIPTS[(i // len(ADDRESS_FORMS)) % len(SCRIPTS)]
    noise = NOISE_LEVELS[(i // 5) % len(NOISE_LEVELS)]
    return form, script, noise


def build_task(domain: str, index: int, draft: Draft) -> Task:
    form, script, noise = assignment_for(index)
    task_id = f"{domain}-{index + 1:04d}"
    dom = load_domain(domain)

    expected = [ExpectedAction(tool=tool, args=args) for tool, args in draft.expected_actions]
    task = Task(
        id=task_id,
        domain=domain,
        user=TaskUser(
            persona=persona_for(index),
            address_form=form,  # type: ignore[arg-type]
            script=script,  # type: ignore[arg-type]
            noise=noise,  # type: ignore[arg-type]
            instructions=draft.instructions,
            known_info=draft.known_info,
        ),
        expected_actions=expected,
        required_outputs=[],  # filled after replay
        forbidden_actions=draft.forbidden_actions,
        final_db_hash="sha256:" + "0" * 64,  # replaced after replay
        difficulty=draft.difficulty,  # type: ignore[arg-type]
        notes=draft.notes,
    )

    db, tool_outputs, error = execute_actions(task, dom)
    if error is not None:
        raise SystemExit(
            f"[gen] {task_id}: replay failed: {error}\n" f"  actions: {draft.expected_actions}"
        )
    if callable(draft.required_outputs):
        task.required_outputs = draft.required_outputs(tool_outputs)
    else:
        task.required_outputs = list(draft.required_outputs)
    task.final_db_hash = db_hash(db)
    return task


def build_tasks(domain: str, drafts: list[Draft]) -> list[Task]:
    tasks = [build_task(domain, i, d) for i, d in enumerate(drafts)]
    # sanity: ids unique and every task still replays after finalisation
    ids = [t.id for t in tasks]
    if len(set(ids)) != len(ids):
        raise SystemExit(f"[gen] duplicate task ids in {domain}")
    dom = load_domain(domain)
    for task in tasks:
        result = replay(task, dom)
        if not result.ok:
            raise SystemExit(f"[gen] {task.id}: post-check failed: {result.error}")
    return tasks


def write_tasks(domain: str, tasks: list[Task]) -> Path:
    out = ROOT / "domains" / domain / "tasks.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for task in tasks:
            fh.write(task.model_dump_json(exclude_none=True) + "\n")
    return out


def generate(domain: str, drafts: list[Draft]) -> list[Task]:
    tasks = build_tasks(domain, drafts)
    path = write_tasks(domain, tasks)
    print(f"[gen] {domain}: wrote {len(tasks)} tasks -> {path}")
    return tasks
