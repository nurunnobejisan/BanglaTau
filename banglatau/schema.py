"""Task schema: pydantic models plus a loader/validator for ``tasks.jsonl``.

Every task in the benchmark must be *executable*: the oracle runner replays
``expected_actions`` against the domain database and the resulting state must
hash to ``final_db_hash``.  ``banglatau oracle --all`` enforces this in CI.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from banglatau.hashing import canonical_json
from banglatau.paths import domains_dir

__all__ = [
    "AddressForm",
    "CMIStats",
    "Difficulty",
    "ExpectedAction",
    "Script",
    "Task",
    "TaskMeta",
    "TaskUser",
    "load_tasks",
    "validate_tasks",
]

AddressForm = Literal["tui", "tumi", "apni"]
Script = Literal["bangla", "banglish", "mixed"]
Noise = Literal["low", "med", "high"]
Difficulty = Literal["easy", "hard", "refusal"]

_TASK_ID_RE = re.compile(r"^(?P<domain>[a-z]+)-(?P<num>\d{4,})$")
_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


class TaskUser(BaseModel):
    """The simulated user's profile.

    ``instructions`` is the *private* goal given only to the user simulator
    (never to the agent).  ``known_info`` holds facts the user knows and will
    reveal when asked.
    """

    persona: str
    address_form: AddressForm
    script: Script
    noise: Noise
    instructions: str
    known_info: dict[str, str] = Field(default_factory=dict)
    model_config = {"extra": "forbid"}


class ExpectedAction(BaseModel):
    """One tool call the oracle will replay."""

    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    model_config = {"extra": "forbid"}


class CMIStats(BaseModel):
    """Token-level Code-Mixing Index (Gambäck & Das, 2014) statistics."""

    cmi: float = Field(ge=0.0, le=100.0)
    switch_points: int = Field(ge=0)
    n_tokens: int = Field(ge=0)
    n_bn: int = Field(ge=0)
    n_en: int = Field(ge=0)
    n_universal: int = Field(ge=0)
    n_unknown: int = Field(ge=0)
    n_ambiguous: int = Field(ge=0)
    dominant: Literal["bn", "en", "none"]
    field: str
    tagger_version: str
    lexicon_sha: str
    model_config = {"extra": "forbid"}


class TaskMeta(BaseModel):
    """Typed optional metadata attached to a benchmark task."""

    cmi: CMIStats | None = None
    model_config = {"extra": "forbid"}


class Task(BaseModel):
    """A single benchmark task (one user goal + ground truth)."""

    id: str
    domain: str
    user: TaskUser
    expected_actions: list[ExpectedAction] = Field(default_factory=list)
    required_outputs: list[str] = Field(default_factory=list)
    forbidden_actions: list[str] = Field(default_factory=list)
    final_db_hash: str
    difficulty: Difficulty = "easy"
    notes: str = ""
    meta: TaskMeta = Field(default_factory=TaskMeta)
    model_config = {"extra": "forbid"}

    @field_validator("id")
    @classmethod
    def _id_format(cls, v: str) -> str:
        if not _TASK_ID_RE.match(v):
            raise ValueError(f"task id {v!r} must look like 'mfs-0042'")
        return v

    @field_validator("final_db_hash")
    @classmethod
    def _hash_format(cls, v: str) -> str:
        if not _HASH_RE.match(v):
            raise ValueError(f"final_db_hash {v!r} must be 'sha256:' + 64 hex chars")
        return v

    @field_validator("required_outputs")
    @classmethod
    def _outputs_nonempty(cls, v: list[str]) -> list[str]:
        for out in v:
            if not out.strip():
                raise ValueError("required_outputs entries must be non-empty strings")
        return v


def load_tasks(domain: str, root: Path | None = None) -> list[Task]:
    """Load and validate ``domains/<domain>/tasks.jsonl``."""
    base = root or domains_dir()
    path = base / domain / "tasks.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"no tasks file for domain {domain!r}: {path}")
    tasks: list[Task] = []
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
            try:
                task = Task.model_validate(data)
            except Exception as exc:  # pydantic ValidationError
                raise ValueError(f"{path}:{lineno}: schema error: {exc}") from exc
            if task.domain != domain:
                raise ValueError(
                    f"{path}:{lineno}: task {task.id} declares domain "
                    f"{task.domain!r} but lives in domain {domain!r}"
                )
            expected_id = f"{domain}-{task.id.split('-', 1)[1]}"
            if task.id != expected_id:
                raise ValueError(f"{path}:{lineno}: task id {task.id} must start with '{domain}-'")
            tasks.append(task)
    return tasks


def validate_tasks(root: Path | None = None) -> dict[str, list[Task]]:
    """Load every domain's tasks; raise on the first schema violation."""
    base = root or domains_dir()
    result: dict[str, list[Task]] = {}
    for domain_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        if not (domain_dir / "tasks.jsonl").exists():
            continue  # a domain directory may exist before its tasks are generated
        result[domain_dir.name] = load_tasks(domain_dir.name, root=base)
    return result


def task_fingerprint(task: Task) -> str:
    """Stable fingerprint of a task's ground truth (for provenance in results)."""
    payload = {
        "id": task.id,
        "expected_actions": [a.model_dump() for a in task.expected_actions],
        "required_outputs": task.required_outputs,
        "forbidden_actions": task.forbidden_actions,
        "final_db_hash": task.final_db_hash,
    }
    return canonical_json(payload)
