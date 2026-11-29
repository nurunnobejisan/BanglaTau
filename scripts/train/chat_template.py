"""Bridge between abstract SFT tool calls and a model's native chat template.

Phase 3 stores tool calls in a small abstract form::

    {"name": "get_balance", "args": {"phone": "..."}}

At training time (Phase 6b) they are converted to OpenAI function-call dicts
and passed to ``tokenizer.apply_chat_template(..., tools=...)`` so the token
sequence matches what vLLM's tool-call parser sees at evaluation.  This module
keeps that conversion testable without transformers/torch installed.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from typing import Any

__all__ = [
    "AbstractToolCall",
    "apply_native_template",
    "parse_native_tool_calls",
    "to_openai_tools",
]

AbstractToolCall = dict[str, Any]  # {"name": str, "args": dict}

_MARKER = "TOOL_CALLS_JSON:"


def to_openai_tools(tool_schemas: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return OpenAI function schemas, dropping anything that is not a function."""
    return [tool for tool in tool_schemas if tool.get("type") == "function"]


def _as_abstract(call: Any) -> AbstractToolCall:
    if isinstance(call, dict) and "name" in call:
        return {"name": str(call["name"]), "args": dict(call.get("args") or {})}
    fn = (call or {}).get("function", call)
    args = fn.get("arguments", {})
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            args = {}
    return {"name": fn.get("name", ""), "args": dict(args)}


def to_openai_calls(calls: Sequence[Any]) -> list[dict[str, Any]]:
    """Convert abstract or OpenAI-style calls into OpenAI function-call dicts."""
    out: list[dict[str, Any]] = []
    for call in calls:
        abstract = _as_abstract(call)
        out.append(
            {
                "type": "function",
                "id": f"call_{abs(hash(json.dumps(abstract, sort_keys=True))) % 10**8:08d}",
                "function": {
                    "name": abstract["name"],
                    "arguments": json.dumps(abstract["args"], ensure_ascii=False, sort_keys=True),
                },
            }
        )
    return out


def apply_native_template(
    tokenizer: Any,
    messages: Sequence[dict[str, Any]],
    tools: Sequence[dict[str, Any]],
    *,
    add_generation_prompt: bool = False,
) -> str:
    """Render ``messages`` with the model's own chat template and tool schemas.

    ``tokenizer`` is any object exposing ``apply_chat_template`` (HF
    tokenizers, vLLM tokenizers, or a test double).  Heavy dependencies are
    intentionally imported by the caller, never here.
    """
    rendered = tokenizer.apply_chat_template(
        list(messages),
        tools=to_openai_tools(tools),
        tokenize=False,
        add_generation_prompt=add_generation_prompt,
    )
    return rendered if isinstance(rendered, str) else str(rendered)


def _canonical_calls(text: str) -> list[AbstractToolCall]:
    """Parse the deterministic fallback rendering used when no model parser is set.

    Model families with an official vLLM tool-call parser should pass that
    parser instead (see ``parse_native_tool_calls``'s ``parser`` argument).
    """
    calls: list[AbstractToolCall] = []
    for match in re.finditer(re.escape(_MARKER) + r"(.+)", text):
        try:
            payload = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if isinstance(item, dict) and "name" in item:
                calls.append(_as_abstract(item))
    return calls


def parse_native_tool_calls(
    rendered: str,
    *,
    parser: Callable[[str], list[AbstractToolCall]] | None = None,
) -> list[AbstractToolCall]:
    """Extract tool calls from a rendered prompt/response.

    With ``parser=None`` the deterministic ``TOOL_CALLS_JSON:`` fallback is
    used; pass a model-specific vLLM parser to verify a real tokenizer.
    """
    return parser(rendered) if parser is not None else _canonical_calls(rendered)


class StubTokenizer:
    """Deterministic stand-in for a HF tokenizer used in CPU tests.

    It renders tool-call messages using the ``TOOL_CALLS_JSON:`` marker, which
    :func:`parse_native_tool_calls` reads back.  It is not a real model's
    template; its purpose is to exercise the conversion contract.
    """

    def apply_chat_template(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tokenize: bool = False,
        add_generation_prompt: bool = False,
    ) -> str:
        lines: list[str] = []
        for message in messages:
            role = message.get("role", "")
            content = message.get("content") or ""
            lines.append(f"<|{role}|>{content}")
            for call in message.get("tool_calls") or []:
                abstract = _as_abstract(call)
                lines.append(_MARKER + json.dumps(abstract, ensure_ascii=False, sort_keys=True))
        if add_generation_prompt:
            lines.append("<|assistant|>")
        return "\n".join(lines)
