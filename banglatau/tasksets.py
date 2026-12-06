"""Versioned taskset manifest, duplicate detection, and integrity verification."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from banglatau import __version__
from banglatau.domains import list_domains
from banglatau.paths import domains_dir, repo_root
from banglatau.realism.fingerprint import condition_fingerprint_sha256
from banglatau.schema import Task, load_tasks

__all__ = [
    "CONDITIONS",
    "DuplicateGroup",
    "build_manifest",
    "find_duplicates",
    "load_manifest",
    "normalize_instructions",
    "sha256_file",
    "verify_taskset",
]

SCHEMA_VERSION = "1.0"
CONDITIONS: tuple[str, ...] = ("C0", "C1", "C2", "C3")


@dataclass(frozen=True)
class DuplicateGroup:
    """Tasks within a domain sharing instructions or expected actions."""

    domain: str
    reason: str
    task_ids: tuple[str, ...]


def normalize_instructions(text: str) -> str:
    """NFC-normalise, collapse whitespace, and casefold ``user.instructions``."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip().casefold()


def find_duplicates(tasks_by_domain: dict[str, list[Task]]) -> list[DuplicateGroup]:
    """Return duplicate groups per domain (ignoring language):

    1. identical normalized ``user.instructions``
    2. identical ``expected_actions``
    """
    dups: list[DuplicateGroup] = []
    for domain, tasks in sorted(tasks_by_domain.items()):
        by_inst: dict[str, list[str]] = defaultdict(list)
        by_act: dict[str, list[str]] = defaultdict(list)
        for task in tasks:
            by_inst[normalize_instructions(task.user.instructions)].append(task.id)
            if task.expected_actions:
                act_key = json.dumps(
                    [a.model_dump() for a in task.expected_actions], sort_keys=True
                )
                by_act[act_key].append(task.id)

        for _, ids in sorted(by_inst.items()):
            if len(ids) > 1:
                dups.append(
                    DuplicateGroup(domain=domain, reason="instructions", task_ids=tuple(ids))
                )
        for _, ids in sorted(by_act.items()):
            if len(ids) > 1:
                dups.append(
                    DuplicateGroup(domain=domain, reason="expected_actions", task_ids=tuple(ids))
                )
    return dups


def _domain_splits(tasks: list[Task]) -> dict[str, dict[str, int]]:
    return {
        "script": dict(sorted(Counter(str(t.user.script) for t in tasks).items())),
        "address_form": dict(sorted(Counter(str(t.user.address_form) for t in tasks).items())),
        "noise": dict(sorted(Counter(str(t.user.noise) for t in tasks).items())),
        "difficulty": dict(sorted(Counter(str(t.difficulty) for t in tasks).items())),
    }


def _check_balance(domain: str, splits: dict[str, dict[str, int]]) -> list[str]:
    errors: list[str] = []
    for field_name, keys in (
        ("script", ("bangla", "mixed")),
        ("address_form", ("tui", "tumi", "apni")),
        ("noise", ("low", "med", "high")),
    ):
        counts = [splits[field_name].get(k, 0) for k in keys]
        if max(counts) - min(counts) > 1:
            errors.append(f"{domain}: unbalanced {field_name} counts {splits[field_name]}")
    return errors


def sha256_file(path: Path) -> str:
    """Return ``sha256:<hex>`` of the raw bytes of ``path``."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return f"sha256:{digest}"


def _benchmark_files(dom_root: Path) -> list[tuple[str, Path]]:
    """Return ``(manifest_key, absolute_path)`` for every benchmark-defining domain file."""
    entries: list[tuple[str, Path]] = []
    for name in list_domains(root=dom_root):
        d_dir = dom_root / name
        for fname in (
            "tasks.jsonl",
            "db.json",
            "user_state.json",
            "policy.en.md",
            "policy.bn.md",
            "tools.py",
        ):
            fpath = d_dir / fname
            if fpath.exists():
                entries.append((f"domains/{name}/{fname}", fpath))
    return entries


def build_manifest(
    version: str = "v1.0",
    *,
    dom_root: Path | None = None,
    created: str | None = None,
) -> dict[str, Any]:
    """Build a frozen taskset manifest dict from the current domains."""
    root = dom_root or domains_dir()
    per_domain: dict[str, int] = {}
    per_domain_splits: dict[str, dict[str, dict[str, int]]] = {}

    for name in list_domains(root=root):
        tasks = load_tasks(name, root=root)
        per_domain[name] = len(tasks)
        per_domain_splits[name] = _domain_splits(tasks)

    files = {rel: sha256_file(fpath) for rel, fpath in _benchmark_files(root)}

    return {
        "version": version,
        "created": created or date.today().isoformat(),
        "schema_version": SCHEMA_VERSION,
        "package_version": __version__,
        "conditions": list(CONDITIONS),
        "total_tasks": sum(per_domain.values()),
        "per_domain_counts": per_domain,
        "per_domain_splits": per_domain_splits,
        "condition_fingerprint_sha256": condition_fingerprint_sha256(),
        "simulator_defaults": {
            "default_user_spec": "mock/user",
            "reference_user_spec": None,
            "reference_user_spec_note": (
                "Phase 2 pins the official simulator model; leaderboard results must use "
                "reference_user_spec, not mock/user."
            ),
            "episodes_per_leaderboard_run_note": (
                "One leaderboard run = total_tasks x 4 conditions (C0-C3) x k trials."
            ),
            "llm_temperature": 0.7,
            "mock_max_turns": 3,
            "episode_max_steps": 30,
            "seed_scheme": "sha256(task.id)[:8]",
        },
        "files": files,
    }


def _manifest_path(version: str) -> Path:
    return Path(__file__).resolve().parent / "tasksets" / version / "manifest.json"


def load_manifest(version: str = "v1.0", *, manifest_file: Path | None = None) -> dict[str, Any]:
    """Load a versioned taskset ``manifest.json``."""
    mpath = manifest_file or _manifest_path(version)
    data: dict[str, Any] = json.loads(mpath.read_text(encoding="utf-8"))
    return data


def _default_dom_root(version: str) -> Path:
    if version != "v1.0":
        candidate = repo_root() / "eval" / version / "domains"
        if candidate.is_dir():
            return candidate
    return domains_dir()


def verify_taskset(
    version: str = "v1.0",
    *,
    manifest_file: Path | None = None,
    dom_root: Path | None = None,
) -> dict[str, Any]:
    """Verify hashes, counts, condition fingerprint, uniqueness, and balance."""
    mpath = manifest_file or _manifest_path(version)
    if not mpath.exists():
        return {"ok": False, "version": version, "errors": [f"missing manifest: {mpath}"]}

    manifest = load_manifest(version, manifest_file=mpath)
    root = dom_root or _default_dom_root(version)
    errors: list[str] = []

    expected_files: dict[str, str] = manifest.get("files", {})
    for rel, expected_hash in sorted(expected_files.items()):
        sub = rel.removeprefix("domains/")
        fpath = root / sub
        if not fpath.exists():
            errors.append(f"missing file: {rel}")
            continue
        actual_hash = sha256_file(fpath)
        if actual_hash != expected_hash:
            errors.append(f"hash mismatch for {rel}: expected {expected_hash}, got {actual_hash}")

    expected_fp = manifest.get("condition_fingerprint_sha256")
    actual_fp = condition_fingerprint_sha256()
    if actual_fp != expected_fp:
        errors.append(
            f"condition_fingerprint_sha256 mismatch: expected {expected_fp}, got {actual_fp}"
        )

    tasks_by_domain: dict[str, list[Task]] = {}
    actual_domain_counts: dict[str, int] = {}
    actual_splits: dict[str, dict[str, dict[str, int]]] = {}
    for name in list_domains(root=root):
        tasks = load_tasks(name, root=root)
        tasks_by_domain[name] = tasks
        actual_domain_counts[name] = len(tasks)
        splits = _domain_splits(tasks)
        actual_splits[name] = splits
        errors.extend(_check_balance(name, splits))

    if actual_domain_counts != manifest.get("per_domain_counts"):
        errors.append(
            f"per_domain_counts mismatch: expected {manifest.get('per_domain_counts')}, got {actual_domain_counts}"
        )
    if actual_splits != manifest.get("per_domain_splits"):
        errors.append(
            f"per_domain_splits mismatch: expected {manifest.get('per_domain_splits')}, got {actual_splits}"
        )

    for d in find_duplicates(tasks_by_domain):
        errors.append(f"duplicate {d.reason} in {d.domain}: {list(d.task_ids)}")

    return {
        "ok": not errors,
        "version": version,
        "total_tasks": sum(actual_domain_counts.values()),
        "condition_fingerprint_sha256": actual_fp,
        "errors": errors,
    }
