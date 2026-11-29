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

from banglatau import __version__
from banglatau.domains import list_domains
from banglatau.paths import domains_dir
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
CONDITIONS: tuple[str, ...] = ("english", "bangla", "banglish", "mixed")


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


def _check_paired_scenarios(tasks_by_domain: dict[str, list[Task]]) -> list[str]:
    """Verify paired completeness, profile consistency, and scenario uniqueness."""
    errors: list[str] = []
    expected_scripts = set(CONDITIONS)
    for domain, tasks in sorted(tasks_by_domain.items()):
        by_sid: dict[str, list[Task]] = defaultdict(list)
        for t in tasks:
            by_sid[t.scenario_id].append(t)

        seen_scenarios: dict[tuple[str, str], str] = {}
        for sid, group in sorted(by_sid.items()):
            scripts = [str(t.user.script) for t in group]
            if len(group) != len(CONDITIONS) or set(scripts) != expected_scripts:
                errors.append(
                    f"scenario {sid} has scripts {sorted(scripts)}, expected {list(CONDITIONS)}"
                )
                continue
            ref = group[0]
            sc_key = (
                normalize_instructions(ref.user.instructions),
                json.dumps([a.model_dump() for a in ref.expected_actions], sort_keys=True),
            )
            if sc_key in seen_scenarios:
                errors.append(
                    f"duplicate scenario in {domain}: {sid} matches {seen_scenarios[sc_key]}"
                )
            else:
                seen_scenarios[sc_key] = sid

            for other in group[1:]:
                for attr in ("address_form", "noise", "instructions", "known_info"):
                    if getattr(other.user, attr) != getattr(ref.user, attr):
                        errors.append(
                            f"scenario {sid}: {other.id} user.{attr} differs from {ref.id}"
                        )
                for attr in (
                    "expected_actions",
                    "required_outputs",
                    "forbidden_actions",
                    "final_db_hash",
                    "difficulty",
                ):
                    if getattr(other, attr) != getattr(ref, attr):
                        errors.append(
                            f"scenario {sid}: {other.id}.{attr} differs from {ref.id}"
                        )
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
    per_domain: dict[str, int] = {}
    per_cell: dict[str, dict[str, int]] = {}
    scenarios_per_domain: dict[str, int] = {}

    for name in list_domains(root=root):
        tasks = load_tasks(name, root=root)
        per_domain[name] = len(tasks)
        scenarios_per_domain[name] = len({t.scenario_id for t in tasks})
        cells: dict[str, int] = dict.fromkeys(CONDITIONS, 0)
        for t in tasks:
            cells[t.user.script] = cells.get(t.user.script, 0) + 1
        per_cell[name] = cells

    files = {rel: sha256_file(fpath) for rel, fpath in _benchmark_files(root)}

    return {
        "version": version,
        "created": created or date.today().isoformat(),
        "schema_version": SCHEMA_VERSION,
        "package_version": __version__,
        "git_commit": generator_commit,
        "paired": True,
        "conditions": list(CONDITIONS),
        "scenarios_per_domain": scenarios_per_domain,
        "total_tasks": sum(per_domain.values()),
        "per_domain_counts": per_domain,
        "per_cell_counts": per_cell,
        "condition_fingerprint_sha256": condition_fingerprint_sha256(),
        "simulator_defaults": {
            "default_user_spec": "mock/user",
            "reference_user_spec": None,
            "reference_user_spec_note": (
                "Phase 2 pins the official simulator model; leaderboard results must use "
                "reference_user_spec, not mock/user."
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


def verify_taskset(
    version: str = "v1.0",
    *,
    manifest_file: Path | None = None,
    dom_root: Path | None = None,
) -> dict[str, Any]:
    """Verify hashes, counts, condition fingerprint, uniqueness, and paired completeness."""
    mpath = manifest_file or _manifest_path(version)
    if not mpath.exists():
        return {"ok": False, "version": version, "errors": [f"missing manifest: {mpath}"]}

    manifest = load_manifest(version, manifest_file=mpath)
    root = dom_root or domains_dir()
    base_parent = root.parent
    errors: list[str] = []

    expected_files: dict[str, str] = manifest.get("files", {})
    for rel, expected_hash in sorted(expected_files.items()):
        fpath = base_parent / rel
        if not fpath.exists():
            errors.append(f"missing file: {rel}")
            continue
        actual_hash = sha256_file(fpath)
        if actual_hash != expected_hash:
            errors.append(
                f"hash mismatch for {rel}: expected {expected_hash}, got {actual_hash}"
            )

    expected_fp = manifest.get("condition_fingerprint_sha256")
    actual_fp = condition_fingerprint_sha256()
    if actual_fp != expected_fp:
        errors.append(
            f"condition_fingerprint_sha256 mismatch: expected {expected_fp}, got {actual_fp}"
        )

    tasks_by_domain: dict[str, list[Task]] = {}
    actual_domain_counts: dict[str, int] = {}
    actual_cell_counts: dict[str, dict[str, int]] = {}
    actual_scenarios: dict[str, int] = {}
    for name in list_domains(root=root):
        tasks = load_tasks(name, root=root)
        tasks_by_domain[name] = tasks
        actual_domain_counts[name] = len(tasks)
        actual_scenarios[name] = len({t.scenario_id for t in tasks})
        cells = dict.fromkeys(CONDITIONS, 0)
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
    if actual_scenarios != manifest.get("scenarios_per_domain"):
        errors.append(
            f"scenarios_per_domain mismatch: expected {manifest.get('scenarios_per_domain')}, got {actual_scenarios}"
        )

    for d in find_duplicates(tasks_by_domain):
        errors.append(f"duplicate task in {d.domain}/{d.script}: {list(d.task_ids)}")

    errors.extend(_check_paired_scenarios(tasks_by_domain))

    return {
        "ok": not errors,
        "version": version,
        "total_tasks": sum(actual_domain_counts.values()),
        "condition_fingerprint_sha256": actual_fp,
        "errors": errors,
    }
