"""Domain loading: db.json, tools.py, policies, tasks for each of the four domains plus cross-domain."""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

from banglatau.domain_api import ToolSpec
from banglatau.paths import domains_dir, tasks_dir
from banglatau.schema import Task, load_tasks

__all__ = [
    "DOMAINS",
    "EXTENDED_DOMAINS",
    "Domain",
    "list_all_domains",
    "list_domains",
    "load_domain",
]


@dataclass
class Domain:
    name: str
    root: Path
    db: dict[str, Any]
    tools: dict[str, ToolSpec]
    policy_en: str
    policy_bn: str
    tasks: list[Task] = field(default_factory=list)

    @property
    def read_tools(self) -> dict[str, ToolSpec]:
        return {k: v for k, v in self.tools.items() if not v.mutating}

    @property
    def write_tools(self) -> dict[str, ToolSpec]:
        return {k: v for k, v in self.tools.items() if v.mutating}

    def fresh_db(self) -> dict[str, Any]:
        """A deep copy of the initial database state (JSON round-trip)."""
        data: dict[str, Any] = json.loads(json.dumps(self.db))
        return data


DOMAINS: tuple[str, ...] = ("mfs", "fcommerce", "bank", "telecom")

# v3.5+/v4.0 executable domains kept under ``tasks/`` so ``domains/`` stays
# frozen for the v1.0 manifest.  Maps benchmark name -> directory under tasks/.
EXTENDED_DOMAINS: dict[str, str] = {
    "multi_session": "c11_multi_session",
    "gov": "gov",
    "policy_rag": "policy_rag",
    "entity": "entity",
}

_cache: dict[str, Domain] = {}


def list_domains(root: Path | None = None) -> list[str]:
    base = root or domains_dir()
    found = sorted(p.name for p in base.iterdir() if p.is_dir() and (p / "db.json").exists())
    return found or list(DOMAINS)


def list_all_domains(root: Path | None = None) -> list[str]:
    """List single domains plus extended suites (cross-domain, C6–C8, C11)."""
    names = list_domains(root=root)
    cross_path = (
        (root / "cross_domain" / "tasks.jsonl")
        if root is not None and (root / "cross_domain" / "tasks.jsonl").exists()
        else (tasks_dir() / "cross_domain" / "tasks.jsonl")
    )
    has_cross = (
        (root is None or root == domains_dir()) and cross_path.exists()
    ) or (root is not None and (root / "cross_domain" / "tasks.jsonl").exists())
    if has_cross and "cross_domain" not in names:
        names.append("cross_domain")

    multi_root = tasks_dir() if root is None or root == domains_dir() else root
    multi_path = multi_root / "c11_multi_session" / "tasks.jsonl"
    if multi_path.exists() and "multi_session" not in names:
        names.append("multi_session")

    for name, directory in EXTENDED_DOMAINS.items():
        if name in {"multi_session"}:
            continue
        path = multi_root / directory / "tasks.jsonl"
        if path.exists() and name not in names:
            names.append(name)

    from banglatau.suites import list_suites

    suite_root = None if root is None or root == domains_dir() else root
    for suite in list_suites(root=suite_root):
        if suite not in names:
            names.append(suite)
    return names


def _load_module(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_cross_domain(root: Path | None = None) -> Domain:
    from banglatau.domains.orchestrator import MultiDomainEnvironment

    env = MultiDomainEnvironment(root=root)
    tasks_path = (
        (root / "cross_domain" / "tasks.jsonl")
        if root is not None
        else (tasks_dir() / "cross_domain" / "tasks.jsonl")
    )
    # Pass root=tasks_dir() so load_tasks resolves against tasks/ not domains/
    tasks = load_tasks("cross_domain", root=tasks_dir() if root is None else root) if tasks_path.exists() else []
    policy_en = env.combined_policy(lang="en")
    policy_bn = env.combined_policy(lang="bn")
    return Domain(
        name="cross_domain",
        root=tasks_path.parent,
        db=env.fresh_state(),
        tools=dict(env.tools),
        policy_en=policy_en,
        policy_bn=policy_bn,
        tasks=tasks,
    )


def _load_multi_session(root: Path | None = None) -> Domain:
    """Load the C11 multi-session domain from ``tasks/c11_multi_session``.

    Keeping it out of ``domains/`` preserves the frozen v1.0 manifest while
    still making C11 a first-class domain for ``oracle --all`` and ``run``.
    """
    return _load_extended_domain("multi_session", root=root)


def _load_extended_domain(name: str, root: Path | None = None) -> Domain:
    """Load a v3.5+/v4.0 executable domain that lives under ``tasks/<dir>``.

    Extended domains (gov, policy_rag, entity) keep their db/tools/policies in
    ``tasks/`` next to their ``tasks.jsonl`` so the frozen ``domains/`` tree —
    and therefore the v1.0 manifest — stays byte-identical.
    """
    directory = EXTENDED_DOMAINS[name]
    base = root or tasks_dir()
    droot = base / directory
    if not droot.is_dir():
        raise KeyError(f"unknown domain {name!r} (looked in {droot})")
    db = json.loads((droot / "db.json").read_text(encoding="utf-8"))
    tools_mod = _load_module(droot / "tools.py", f"banglatau._domtools_{name}")
    tools: dict[str, ToolSpec] = dict(tools_mod.TOOLS)
    policy_en = (droot / "policy.en.md").read_text(encoding="utf-8")
    policy_bn = (droot / "policy.bn.md").read_text(encoding="utf-8")
    tasks = load_tasks(name, root=base) if (droot / "tasks.jsonl").exists() else []
    return Domain(
        name=name,
        root=droot,
        db=db,
        tools=tools,
        policy_en=policy_en,
        policy_bn=policy_bn,
        tasks=tasks,
    )


def _load_suite(root: Path | None = None, name: str = "") -> Domain:
    """Load a condition suite backed by a frozen source domain."""
    from banglatau.suites import load_suite_tasks, suite_source

    source_name = suite_source(name)
    source = load_domain(source_name, root=root)
    tasks = load_suite_tasks(name, root=root)
    return Domain(
        name=name,
        root=tasks_dir() / name,
        db=source.db,
        tools=source.tools,
        policy_en=source.policy_en,
        policy_bn=source.policy_bn,
        tasks=tasks,
    )


def load_domain(name: str, root: Path | None = None) -> Domain:
    """Load (and cache) a domain's database, tools, policies and tasks."""
    if name in _cache and root is None:
        return _cache[name]
    from banglatau.suites import is_suite

    if is_suite(name):
        domain = _load_suite(root=root, name=name)
        if root is None:
            _cache[name] = domain
        return domain
    if name == "cross_domain":
        domain = _load_cross_domain(root=root)
        if root is None:
            _cache[name] = domain
        return domain
    if name == "multi_session":
        domain = _load_multi_session(root=root)
        if root is None:
            _cache[name] = domain
        return domain
    if name in EXTENDED_DOMAINS and name != "multi_session":
        domain = _load_extended_domain(name, root=root)
        if root is None:
            _cache[name] = domain
        return domain

    base = root or domains_dir()
    droot = base / name
    if not droot.is_dir():
        raise KeyError(f"unknown domain {name!r} (looked in {base})")

    db = json.loads((droot / "db.json").read_text(encoding="utf-8"))
    tools_mod = _load_module(droot / "tools.py", f"banglatau._domtools_{name}")
    tools: dict[str, ToolSpec] = dict(tools_mod.TOOLS)
    policy_en = (droot / "policy.en.md").read_text(encoding="utf-8")
    policy_bn = (droot / "policy.bn.md").read_text(encoding="utf-8")
    # tasks.jsonl may not exist yet while a generator is creating it
    tasks = load_tasks(name, root=base) if (droot / "tasks.jsonl").exists() else []

    domain = Domain(
        name=name,
        root=droot,
        db=db,
        tools=tools,
        policy_en=policy_en,
        policy_bn=policy_bn,
        tasks=tasks,
    )
    if root is None:
        _cache[name] = domain
    return domain
