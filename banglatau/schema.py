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
from banglatau.paths import domains_dir, tasks_dir

__all__ = [
    "AddressForm",
    "AudioSpec",
    "ClientAction",
    "Difficulty",
    "ExpectedAction",
    "Script",
    "Task",
    "TaskSession",
    "TaskUser",
    "load_tasks",
    "validate_tasks",
]

AddressForm = Literal["tui", "tumi", "apni"]
Script = Literal["bangla", "mixed"]
Noise = Literal["low", "med", "high"]
Difficulty = Literal["easy", "hard", "refusal"]

# Underscores are allowed for train-only OOD domains (e.g. utility_bill-5001);
# the frozen v1.0 ids remain unchanged.
_TASK_ID_RE = re.compile(r"^(?P<domain>[a-z][a-z0-9_]*)-(?P<num>\d{4,})$")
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
    """One tool call the oracle will replay.

    ``actor`` records *who* performs the call in a dual-control (v3.5) episode:
    ``agent`` calls backend tools, ``user`` executes client-side tools on their
    own device (OTP entry, QR payment, document upload).  The default keeps
    every pre-v3.5 task unchanged.
    """

    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    actor: Literal["agent", "user"] = "agent"
    model_config = {"extra": "forbid"}


class ClientAction(ExpectedAction):
    """A client-side (user-executed) tool call the agent must guide.

    ``guidance_keywords`` are phrases the agent's Bangla/Banglish instructions
    must contain for the affordance simulator to attempt the action; the dual
    judge uses them to attribute ``user_guidance_communication_error``.
    """

    guidance_keywords: list[str] = Field(default_factory=list)


class AudioSpec(BaseModel):
    """C10 voice input: a local audio fixture plus its ground-truth transcript.

    ``path`` points inside ``banglatau/voice/fixtures/``; ``transcript`` is what
    a perfect local ASR backend would return, and the benchmark's ground-truth
    adapter reproduces it deterministically so oracle replay stays sound.
    """

    path: str
    transcript: str
    modality: str = "audio"
    snr_db: float | None = None
    backend: str = "ground-truth"
    model_config = {"extra": "forbid"}


class TaskSession(BaseModel):
    """One conversation in a multi-session (C11) episode.

    ``advance_hours`` is applied by the harness *before* the session starts.
    Session-level instructions/persona override the task-level defaults so a
    returning customer can reveal new facts without the agent seeing them early.
    """

    advance_hours: int = Field(default=0, ge=0, le=24 * 30)
    instructions: str | None = None
    known_info: dict[str, str] | None = None
    address_form: AddressForm | None = None
    persona: str | None = None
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
    mounted_domains: list[str] = Field(default_factory=list)
    linked_identifiers: dict[str, str] = Field(default_factory=dict)
    source_domain: str | None = None
    condition_tag: str | None = None
    injected_payload: dict[str, Any] | None = None
    initial_clock: str | None = None
    sessions: list[TaskSession] = Field(default_factory=list)
    expected_client_actions: list[ClientAction] = Field(default_factory=list)
    audio: AudioSpec | None = None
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
    """Load and validate ``domains/<domain>/tasks.jsonl`` or extended tasksets."""
    base = root or domains_dir()
    path = base / domain / "tasks.jsonl"
    if domain == "multi_session":
        candidates = [
            base / "c11_multi_session" / "tasks.jsonl",
            base / "multi_session" / "tasks.jsonl",
            base / "tasks.jsonl",
            tasks_dir() / "c11_multi_session" / "tasks.jsonl",
        ]
        path = next((candidate for candidate in candidates if candidate.exists()), path)
    elif not path.exists() and root is None:
        # v3.0+ suites live under ``tasks/<domain>/tasks.jsonl`` so the frozen
        # ``domains/`` tree (and its v1.0 manifest hashes) stays untouched.
        alt = tasks_dir() / domain / "tasks.jsonl"
        if alt.exists():
            path = alt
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


def validate_tasks(
    root: Path | None = None, *, include_cross_domain: bool = False
) -> dict[str, list[Task]]:
    """Load every domain's tasks; raise on the first schema violation."""
    base = root or domains_dir()
    result: dict[str, list[Task]] = {}
    for domain_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        if not (domain_dir / "tasks.jsonl").exists():
            continue  # a domain directory may exist before its tasks are generated
        result[domain_dir.name] = load_tasks(domain_dir.name, root=base)
    if include_cross_domain and root is None:
        cross_path = tasks_dir() / "cross_domain" / "tasks.jsonl"
        if cross_path.exists():
            result["cross_domain"] = load_tasks("cross_domain", root=None)
        multi_path = tasks_dir() / "c11_multi_session" / "tasks.jsonl"
        if multi_path.exists():
            result["multi_session"] = load_tasks("multi_session", root=tasks_dir())
        from banglatau.suites import list_suites

        for suite in list_suites():
            result[suite] = load_tasks(suite)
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
