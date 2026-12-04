"""Plugin contracts for environments, modality adapters, and knowledge stores.

The interfaces are structural (``typing.Protocol``) so existing classes satisfy
them without inheritance.  A single :data:`registry` is shared by the CLI,
MCP server, and evaluation runner; later releases register their modules at
import time.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from banglatau.domain_api import ToolSpec
from banglatau.hashing import db_hash

__all__ = [
    "DomainEnvironment",
    "EnvironmentController",
    "KnowledgeStore",
    "ModalityAdapter",
    "ModalityResult",
    "PluginRegistry",
    "PolicyDocument",
    "registry",
]


@dataclass(frozen=True)
class ModalityResult:
    """Normalised output of a modality adapter (ASR/TTS/OCR/...)."""

    text: str
    transcript: str
    modality: str
    confidence: float | None = None
    snr_db: float | None = None
    backend: str = "ground-truth"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PolicyDocument:
    """One effective-dated policy / circular chunk returned by a knowledge store."""

    doc_id: str
    title: str
    text: str
    domain: str
    effective_date: str
    source: str = ""
    tags: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "text": self.text,
            "domain": self.domain,
            "effective_date": self.effective_date,
            "source": self.source,
            "tags": list(self.tags),
        }


@runtime_checkable
class EnvironmentController(Protocol):
    """Executable environment contract used by the runner and MCP server."""

    name: str

    def reset(self, task: Any | None = None) -> dict[str, Any]: ...

    def tools_for(self, actor: str = "agent") -> dict[str, ToolSpec]: ...

    def execute(
        self,
        name: str,
        args: Mapping[str, Any],
        *,
        actor: str = "agent",
    ) -> dict[str, Any]: ...

    def state(self) -> dict[str, Any]: ...

    def state_hash(self) -> str: ...


@runtime_checkable
class ModalityAdapter(Protocol):
    """Convert an external modality (audio, image) into benchmark text."""

    modality: str

    def to_text(self, payload: bytes | str | Path) -> ModalityResult: ...

    def from_text(self, text: str) -> bytes: ...


@runtime_checkable
class KnowledgeStore(Protocol):
    """Effective-dated policy retrieval used by C9 tasks."""

    def search(
        self,
        query: str,
        *,
        effective_date: str | None = None,
        domain: str | None = None,
        k: int = 5,
    ) -> list[PolicyDocument]: ...

    def get(self, doc_id: str) -> PolicyDocument | None: ...

    def count(self) -> int: ...


class DomainEnvironment:
    """Adapter that turns a loaded :class:`banglatau.domains.Domain` into a controller."""

    def __init__(self, domain: Any, *, db: dict[str, Any] | None = None) -> None:
        self.domain = domain
        self.name = str(getattr(domain, "name", "domain"))
        self._db: dict[str, Any] = db if db is not None else domain.fresh_db()

    # -- lifecycle -----------------------------------------------------
    def reset(self, task: Any | None = None) -> dict[str, Any]:
        self._db = self.domain.fresh_db()
        return self._db

    # -- tools ---------------------------------------------------------
    def tools_for(self, actor: str = "agent") -> dict[str, ToolSpec]:
        tools: dict[str, ToolSpec] = dict(self.domain.tools)
        if actor == "agent":
            return {
                name: spec
                for name, spec in tools.items()
                if getattr(spec, "audience", "agent") == "agent"
            }
        return {
            name: spec
            for name, spec in tools.items()
            if getattr(spec, "audience", "agent") in {actor, "any"}
        }

    def execute(
        self,
        name: str,
        args: Mapping[str, Any],
        *,
        actor: str = "agent",
    ) -> dict[str, Any]:
        from banglatau.domain_api import ToolError

        tools = self.tools_for(actor)
        spec = tools.get(name)
        if spec is None:
            raise ToolError(f"tool {name!r} is not available to {actor}")
        parsed = spec.args_model.model_validate(dict(args))
        return spec.fn(self._db, parsed)

    # -- state ---------------------------------------------------------
    def state(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._db))

    def state_hash(self) -> str:
        return db_hash(self._db)


class PluginRegistry:
    """Tiny deterministic registry for release modules."""

    def __init__(self) -> None:
        self.environments: dict[str, EnvironmentController] = {}
        self.modalities: dict[str, ModalityAdapter] = {}
        self.knowledge: dict[str, KnowledgeStore] = {}

    def register_environment(
        self, name: str, environment: EnvironmentController
    ) -> EnvironmentController:
        self.environments[name] = environment
        return environment

    def register_modality(self, name: str, adapter: ModalityAdapter) -> ModalityAdapter:
        self.modalities[name] = adapter
        return adapter

    def register_knowledge(self, name: str, store: KnowledgeStore) -> KnowledgeStore:
        self.knowledge[name] = store
        return store

    def environment(self, name: str) -> EnvironmentController:
        return self.environments[name]

    def modality(self, name: str) -> ModalityAdapter:
        return self.modalities[name]

    def knowledge_store(self, name: str = "default") -> KnowledgeStore:
        return self.knowledge[name]

    def snapshot(self) -> dict[str, list[str]]:
        return {
            "environments": sorted(self.environments),
            "modalities": sorted(self.modalities),
            "knowledge": sorted(self.knowledge),
        }


registry = PluginRegistry()


def register_environment(name: str) -> Callable[[EnvironmentController], EnvironmentController]:
    def deco(obj: EnvironmentController) -> EnvironmentController:
        return registry.register_environment(name, obj)

    return deco


def register_modality(name: str) -> Callable[[ModalityAdapter], ModalityAdapter]:
    def deco(obj: ModalityAdapter) -> ModalityAdapter:
        return registry.register_modality(name, obj)

    return deco


def register_knowledge(name: str) -> Callable[[KnowledgeStore], KnowledgeStore]:
    def deco(obj: KnowledgeStore) -> KnowledgeStore:
        return registry.register_knowledge(name, obj)

    return deco


# Importing these modules registers the built-in v4.0 plugins.  The imports are
# deliberately lazy-friendly: a missing optional dependency (faster-whisper)
# never prevents the core package from importing.
def _register_builtins() -> None:  # pragma: no cover - import side effects
    try:
        from banglatau.knowledge.store import default_store

        registry.register_knowledge("default", default_store())
    except Exception:
        pass
    try:
        from banglatau.voice.adapter import GroundTruthAudioAdapter

        registry.register_modality("audio", GroundTruthAudioAdapter())
    except Exception:
        pass


_register_builtins()
