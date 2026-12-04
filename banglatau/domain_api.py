"""Shared API for domain tool modules (``domains/<d>/tools.py``).

A domain exposes its tools as two registries:

* ``READ``  – pure lookups that never mutate the database
* ``WRITE`` – deterministic state transitions that mutate it in place

Each tool is a pure function ``fn(db, args) -> dict`` where ``args`` is a
validated pydantic model and ``db`` is the plain dict loaded from ``db.json``.
Tools never touch the network, the clock, or randomness: given the same DB and
arguments they always produce the same result, which is what makes the oracle
replay in CI sound.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, TypeVar, get_type_hints

from pydantic import BaseModel

_ArgsT = TypeVar("_ArgsT", bound=BaseModel)

__all__ = ["ToolError", "ToolSpec", "tool"]


class ToolError(Exception):
    """Raised by a tool when preconditions fail (insufficient balance, ...).

    The message is what the agent/user would be told; the oracle treats an
    unexpected ``ToolError`` as a failed replay.
    """


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    description_bn: str
    args_model: type[BaseModel]
    fn: Callable[[dict[str, Any], Any], dict[str, Any]]
    mutating: bool
    # v3.5 dual control: "agent" tools run on the backend; "user" tools are
    # client-side affordances (OTP entry, QR payment, document upload) that the
    # simulated user executes on their own device.  "any" is callable by both.
    audience: Literal["agent", "user", "any"] = "agent"

    def openai_schema(self, lang: str = "en") -> dict[str, Any]:
        """OpenAI-style function schema for native function calling.

        The parameters are pydantic's JSON Schema, so nested list items, enums
        and field descriptions survive — important because tool descriptions are
        one of the conditions the benchmark ablates (C0–C3).
        """
        desc = self.description_bn if lang == "bn" else self.description
        parameters = self.args_model.model_json_schema()
        parameters.pop("title", None)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": desc,
                "parameters": parameters,
            },
        }


def tool(
    registry: dict[str, ToolSpec],
    name: str,
    *,
    description: str,
    description_bn: str,
    mutating: bool,
    audience: Literal["agent", "user", "any"] = "agent",
) -> Callable[[Callable[[dict[str, Any], _ArgsT], dict[str, Any]]], Callable[[dict[str, Any], _ArgsT], dict[str, Any]]]:
    """Register ``fn`` in ``registry`` under ``name``."""

    def deco(fn: Callable[[dict[str, Any], _ArgsT], dict[str, Any]]) -> Callable[[dict[str, Any], _ArgsT], dict[str, Any]]:
        # The pydantic args model is the single annotation on the second parameter.
        # Resolve string annotations (from `from __future__ import annotations`).
        hints = get_type_hints(fn)
        args_model = hints.get("args")
        if not (isinstance(args_model, type) and issubclass(args_model, BaseModel)):
            raise TypeError(f"tool {name!r}: 'args' must be annotated with a pydantic model")
        registry[name] = ToolSpec(
            name=name,
            description=description,
            description_bn=description_bn,
            args_model=args_model,
            fn=fn,
            mutating=mutating,
            audience=audience,
        )
        return fn

    return deco


def read_tools(registry: dict[str, ToolSpec]) -> dict[str, ToolSpec]:
    return {k: v for k, v in registry.items() if not v.mutating}


def write_tools(registry: dict[str, ToolSpec]) -> dict[str, ToolSpec]:
    return {k: v for k, v in registry.items() if v.mutating}
