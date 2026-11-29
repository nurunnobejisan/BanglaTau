"""Versioned taskset manifest, duplicate detection, and integrity verification."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from banglatau.domains import list_domains
from banglatau.paths import domains_dir
from banglatau.realism.fingerprint import condition_fingerprint_sha256
from banglatau.schema import Task, load_tasks

__all__ = [
    "DuplicateGroup",
    "build_manifest",
    "find_duplicates",
    "normalize_instructions",
    "sha256_file",
    "verify_taskset",
]

SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class DuplicateGroup:
    """Tasks sharing ``(domain, script, normalized_instructions)``."""

    domain: str
    script: str
    instructions: str
    task_ids: tuple[str, ...]


def normalize_instructions(text: str) -> str:
    """NFC-normalise, collapse whitespace, and casefold ``user.instructions``."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip().casefold()


def find_duplicates(tasks_by_domain: dict[str, list[Task]]) -> list[DuplicateGroup]:
    """Return duplicate groups within each ``(domain, script)`` pair."""
    buckets: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    raw_by_key: dict[tuple[str, str, str], str] = {}
    for domain, tasks in sorted(tasks_by_domain.items()):
        for task in tasks:
            norm = normalize_instructions(task.user.instructions)
            key: tuple[str, str, str] = (domain, str(task.user.script), norm)
            buckets[key].append(task.id)
            raw_by_key.setdefault(key, task.user.instructions)

    dups: list[DuplicateGroup] = []
    for key, ids in sorted(buckets.items()):
        if len(ids) > 1:
            dups.append(
                DuplicateGroup(
                    domain=key[0],
                    script=key[1],
                    instructions=raw_by_key[key],
                    task_ids=tuple(ids),
                )
            )
    return dups


def sha256_file(path: Path) -> str:
    """Return ``sha256:<hex>`` of the raw bytes of ``path``."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return f"sha256:{digest}"


def _benchmark_files(dom_root: Path) -> list[tuple[str, Path]]:
    """Return ``(manifest_key, absolute_path)`` for every benchmark-defining domain file."""
    entries: list[tuple[str, Path]] = []
    for name in list_domains(root=dom_root):
        d_dir = dom_root / name
        for fname in ("tasks.jsonl", "db.json", "policy.en.md", "policy.bn.md", "tools.py"):
            fpath = d_dir / fname
            if fpath.exists():
                entries.append((f"domains/{name}/{fname}", fpath))
    return entries


def build_manifest(
    version: str = "v1.0",
    *,
    generator_commit: str = "unknown",
    dom_root: Path | None = None,
    created: str | None = None,
) -> dict[str, Any]:
    """Build a frozen taskset manifest dict from the current domains."""
    root = dom_root or domains_dir()
    tasks_by_domain: dict[str, list[Task]] = {}
    per_domain: dict[str, int] = {}
    per_cell: dict[str, dict[str, int]] = {}

    for name in list_domains(root=root):
        tasks = load_tasks(name, root=root)
        tasks_by_domain[name] = tasks
        per_domain[name] = len(tasks)
        cells: dict[str, int] = {"bangla": 0, "banglish": 0, "mixed": 0}
        for t in tasks:
            cells[t.user.script] = cells.get(t.user.script, 0) + 1
        per_cell[name] = cells

    files = {rel: sha256_file(fpath) for rel, fpath in _benchmark_files(root)}

    return {
        "version": version,
        "created": created or date.today().isoformat(),
        "schema_version": SCHEMA_VERSION,
        "generator_commit": generator_commit,
        "total_tasks": sum(per_domain.values()),
        "per_domain_counts": per_domain,
        "per_cell_counts": per_cell,
        "condition_fingerprint_sha256": condition_fingerprint_sha256(),
        "simulator_defaults": {
            "default_user_spec": "mock/user",
            "llm_temperature": 0.7,
            "mock_max_turns": 3,
            "episode_max_steps": 30,
            "seed_scheme": "sha256(task.id)[:8]",
        },
        "files": files,
    }


def _manifest_path(version: str) -> Path:
    return Path(__file__).resolve().parent / "tasksets" / version / "manifest.json"


def verify_taskset(
    version: str = "v1.0",
    *,
    manifest_file: Path | None = None,
    dom_root: Path | None = None,
) -> dict[str, Any]:
    """Verify hashes, counts, condition fingerprint, and uniqueness for ``version``."""
    mpath = manifest_file or _manifest_path(version)
    if not mpath.exists():
        return {"ok": False, "version": version, "errors": [f"missing manifest: {mpath}"]}

    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    root = dom_root or domains_dir()
    base_parent = root.parent
    errors: list[str] = []

    # 1. Raw-byte file hashes
    expected_files: dict[str, str] = manifest.get("files", {})
    for rel, expected_hash in sorted(expected_files.items()):
        # rel is "domains/<domain>/<file>"
        fpath = base_parent / rel
        if not fpath.exists():
            errors.append(f"missing file: {rel}")
            continue
        actual_hash = sha256_file(fpath)
        if actual_hash != expected_hash:
            errors.append(
                f"hash mismatch for {rel}: expected {expected_hash}, got {actual_hash}"
            )

    # 2. Behavioural condition fingerprint
    expected_fp = manifest.get("condition_fingerprint_sha256")
    actual_fp = condition_fingerprint_sha256()
    if actual_fp != expected_fp:
        errors.append(
            f"condition_fingerprint_sha256 mismatch: expected {expected_fp}, got {actual_fp}"
        )

    # 3. Domain and cell counts + duplicates
    tasks_by_domain: dict[str, list[Task]] = {}
    actual_domain_counts: dict[str, int] = {}
    actual_cell_counts: dict[str, dict[str, int]] = {}
    for name in list_domains(root=root):
        tasks = load_tasks(name, root=root)
        tasks_by_domain[name] = tasks
        actual_domain_counts[name] = len(tasks)
        cells = {"bangla": 0, "banglish": 0, "mixed": 0}
        for t in tasks:
            cells[t.user.script] = cells.get(t.user.script, 0) + 1
        actual_cell_counts[name] = cells

    if actual_domain_counts != manifest.get("per_domain_counts"):
        errors.append(
            f"per_domain_counts mismatch: expected {manifest.get('per_domain_counts')}, got {actual_domain_counts}"
        )
    if actual_cell_counts != manifest.get("per_cell_counts"):
        errors.append(
            f"per_cell_counts mismatch: expected {manifest.get('per_cell_counts')}, got {actual_cell_counts}"
        )

    dups = find_duplicates(tasks_by_domain)
    for d in dups:
        errors.append(
            f"duplicate task in {d.domain}/{d.script}: {list(d.task_ids)}"
        )

    return {
        "ok": not errors,
        "version": version,
        "total_tasks": sum(actual_domain_counts.values()),
        "condition_fingerprint_sha256": actual_fp,
        "errors": errors,
    }
