"""Domain loading: db.json, tools.py, policies, tasks for each of the four domains."""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

from banglatau.domain_api import ToolSpec
from banglatau.paths import domains_dir, repo_root
from banglatau.schema import Task, load_tasks

__all__ = ["DOMAINS", "Domain", "list_domains", "load_domain"]


@dataclass
class Domain:
    name: str
    root: Path
    db: dict[str, Any]
    tools: dict[str, ToolSpec]
    policy_en: str
    policy_bn: str
    tasks: list[Task] = field(default_factory=list)
    user_tools: dict[str, ToolSpec] = field(default_factory=dict)
    user_state: dict[str, Any] = field(default_factory=dict)

    @property
    def read_tools(self) -> dict[str, ToolSpec]:
        return {k: v for k, v in self.tools.items() if not v.mutating}

    @property
    def write_tools(self) -> dict[str, ToolSpec]:
        return {k: v for k, v in self.tools.items() if v.mutating}

    def fresh_db(self) -> dict[str, Any]:
        """A deep copy of the initial database state (JSON round-trip)."""
        return json.loads(json.dumps(self.db))

    def fresh_user_state(self, override: dict[str, Any] | None = None) -> dict[str, Any]:
        """A deep copy of the initial user-device state (optionally merged with task override)."""
        base: dict[str, Any] = json.loads(json.dumps(self.user_state))
        if override:
            base.update(json.loads(json.dumps(override)))
        return base


DOMAINS: tuple[str, ...] = ("mfs", "fcommerce", "bank", "telecom")

_cache: dict[str, Domain] = {}


def list_domains(root: Path | None = None) -> list[str]:
    base = root or domains_dir()
    found = sorted(p.name for p in base.iterdir() if (p / "db.json").exists())
    return found or list(DOMAINS)


def _load_module(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_domain(name: str, root: Path | None = None) -> Domain:
    """Load (and cache) a domain's database, tools, policies and tasks."""
    if name in _cache and root is None:
        return _cache[name]
    base = root or domains_dir()
    droot = base / name
    if not droot.is_dir() and root is None:
        v3_candidate = repo_root() / "eval" / "v3.0" / "domains" / name
        if v3_candidate.is_dir():
            base = repo_root() / "eval" / "v3.0" / "domains"
            droot = v3_candidate
    if not droot.is_dir():
        raise KeyError(f"unknown domain {name!r} (looked in {base})")

    db = json.loads((droot / "db.json").read_text(encoding="utf-8"))
    mod_key = f"banglatau._domtools_{name}_{abs(hash(str(droot)))}"
    tools_mod = _load_module(droot / "tools.py", mod_key)
    tools: dict[str, ToolSpec] = dict(tools_mod.TOOLS)
    user_tools: dict[str, ToolSpec] = dict(getattr(tools_mod, "USER_TOOLS", {}) or {})
    user_state_path = droot / "user_state.json"
    user_state: dict[str, Any] = (
        json.loads(user_state_path.read_text(encoding="utf-8"))
        if user_state_path.exists()
        else {}
    )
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
        user_tools=user_tools,
        user_state=user_state,
    )
    if root is None:
        _cache[name] = domain
    return domain
