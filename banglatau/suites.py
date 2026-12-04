"""Condition suites layered on top of the frozen v1.0 domains.

The v1.0 domain task files are frozen byte-for-byte.  v3.0 adds stress
conditions (C6 dialects, C7 ASR noise, C8 indirect injection) as *separate*
task suites under ``tasks/<suite>/tasks.jsonl``.  A suite reuses a source
domain's database and tools, so the oracle can replay the same golden actions
without touching the frozen files.

A suite task declares ``source_domain`` (defaulting to the suite's configured
source) and its own ``condition_tag``.  ``load_domain("<suite>")`` returns a
:class:`banglatau.domains.Domain` whose name is the suite but whose DB/tools
come from the source domain.
"""

from __future__ import annotations

from pathlib import Path

from banglatau.paths import tasks_dir
from banglatau.schema import Task, load_tasks

__all__ = [
    "SUITE_SOURCES",
    "is_suite",
    "list_suites",
    "load_suite_tasks",
    "suite_source",
]

# Suite name -> default source domain.  Individual tasks may override this via
# ``source_domain`` when a suite deliberately spans environments.
SUITE_SOURCES: dict[str, str] = {
    "c6_dialect": "mfs",
    "c7_asr": "mfs",
    "c8_injection": "mfs",
}


def list_suites(root: Path | None = None) -> list[str]:
    """Return suites whose task file exists, in deterministic order."""
    base = root or tasks_dir()
    found: list[str] = []
    for name in SUITE_SOURCES:
        if (base / name / "tasks.jsonl").exists():
            found.append(name)
    return found


def is_suite(name: str) -> bool:
    return name in SUITE_SOURCES


def suite_source(name: str) -> str:
    try:
        return SUITE_SOURCES[name]
    except KeyError as exc:
        raise KeyError(f"unknown suite {name!r}") from exc


def load_suite_tasks(name: str, root: Path | None = None) -> list[Task]:
    """Load a suite's tasks and fill in ``source_domain`` defaults."""
    if not is_suite(name):
        raise KeyError(f"unknown suite {name!r}")
    base = root or tasks_dir()
    path = base / name / "tasks.jsonl"
    if not path.exists():
        return []
    tasks = load_tasks(name, root=base)
    default_source = suite_source(name)
    return [
        task
        if task.source_domain
        else task.model_copy(update={"source_domain": default_source})
        for task in tasks
    ]
