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
from banglatau.kb import CircularDoc, PolicyKBIndex, load_kb_dir, make_kb_tools
from banglatau.paths import domains_dir
from banglatau.schema import Task, load_tasks
from banglatau.user_tools import get_user_tools

__all__ = ["CORE_DOMAINS", "DOMAINS", "Domain", "list_all_domains", "list_domains", "load_domain"]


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
    kb_docs: list[CircularDoc] = field(default_factory=list)
    kb_tools: dict[str, ToolSpec] = field(default_factory=dict)

    def tools_for_condition(self, policy_lang: str = "en") -> dict[str, ToolSpec]:
        if policy_lang == "rag" and self.kb_tools:
            return {**self.tools, **self.kb_tools}
        return self.tools

    @property
    def read_tools(self) -> dict[str, ToolSpec]:
        return {k: v for k, v in self.tools.items() if not v.mutating}

    @property
    def write_tools(self) -> dict[str, ToolSpec]:
        return {k: v for k, v in self.tools.items() if v.mutating}

    def fresh_db(self) -> dict[str, Any]:
        """A deep copy of the initial database state (JSON round-trip)."""
        return json.loads(json.dumps(self.db))


# CORE_DOMAINS preserves the frozen v1.0 4-domain default when root is None
CORE_DOMAINS: tuple[str, ...] = ("mfs", "fcommerce", "bank", "telecom")
DOMAINS: tuple[str, ...] = (
    "mfs",
    "fcommerce",
    "bank",
    "telecom",
    "logistics",
    "utility",
    "utility_bill",
    "rideshare",
    "eticket",
    "telemed",
    "weather_index_insurance",
    "gov_services",
    "edtech",
    "civic_gov",
    "health_ed",
    "agrifin",
)

_cache: dict[str, Domain] = {}


def list_domains(root: Path | None = None, *, include_expanded: bool = False) -> list[str]:
    base = root or domains_dir()
    found = sorted(p.name for p in base.iterdir() if p.is_dir() and (p / "db.json").exists())
    if root is None and not include_expanded:
        core_found = [d for d in found if d in CORE_DOMAINS]
        return core_found or list(CORE_DOMAINS)
    return found or list(CORE_DOMAINS)


def list_all_domains(root: Path | None = None) -> list[str]:
    """Return every domain directory containing ``db.json`` (including v3.0–v5.0 domains)."""
    return list_domains(root=root, include_expanded=True)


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
    if not droot.is_dir():
        raise KeyError(f"unknown domain {name!r} (looked in {base})")

    db = json.loads((droot / "db.json").read_text(encoding="utf-8"))
    mod_tag = f"banglatau._domtools_{name}_{abs(hash(str(droot)))}"
    tools_mod = _load_module(droot / "tools.py", mod_tag)
    tools: dict[str, ToolSpec] = dict(tools_mod.TOOLS)
    mod_user_tools: dict[str, ToolSpec] = dict(getattr(tools_mod, "USER_TOOLS", {}))
    user_tools = get_user_tools(name, extra=mod_user_tools)
    policy_en = (droot / "policy.en.md").read_text(encoding="utf-8")
    policy_bn = (droot / "policy.bn.md").read_text(encoding="utf-8")
    # tasks.jsonl may not exist yet while a generator is creating it
    tasks = load_tasks(name, root=base) if (droot / "tasks.jsonl").exists() else []
    kb_docs = load_kb_dir(droot / "kb")
    kb_tools = make_kb_tools(PolicyKBIndex(kb_docs)) if kb_docs else {}

    domain = Domain(
        name=name,
        root=droot,
        db=db,
        tools=tools,
        policy_en=policy_en,
        policy_bn=policy_bn,
        tasks=tasks,
        user_tools=user_tools,
        kb_docs=kb_docs,
        kb_tools=kb_tools,
    )
    if root is None:
        _cache[name] = domain
    return domain
