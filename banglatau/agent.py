"""Agents: native function calling, ReAct, and a deterministic mock.

The real strategies speak to any tool-calling model through a ``ChatModel``.
The mock agent exists so the whole runner can be exercised offline (CI, demos,
and the ``--dry-run`` flag) without an API key: it replays the task's golden
actions and then states the required outputs.
"""

from __future__ import annotations

import ast
import hashlib
import json
import logging
import os
import random
import re
import shutil
import subprocess
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from banglatau.domain_api import ToolSpec
from banglatau.schema import Task

__all__ = [
    "AgentReply",
    "ChatModel",
    "DailyQuotaExhausted",
    "MockAgent",
    "NativeToolAgent",
    "RateLimitExhausted",
    "ReActAgent",
    "TransientModelError",
    "build_agent_system_prompt",
    "parse_tool_calls",
]

logger = logging.getLogger(__name__)


class RateLimitExhausted(RuntimeError):
    """Raised when per-minute 429 / rate-limit retries are exhausted."""


class TransientModelError(RuntimeError):
    """Raised when connection/timeout/5xx retries are exhausted."""


class ChatModel(Protocol):
    """Minimal chat interface implemented by LiteLLM and test doubles."""

    model_id: str

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]: ...


@dataclass
class AgentReply:
    content: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def build_agent_system_prompt(domain_name: str, policy: str, tools: dict[str, ToolSpec]) -> str:
    names = ", ".join(sorted(tools))
    return (
        f"You are a customer-support agent for the {domain_name} service. "
        "Follow the policy exactly. Never invent fees, balances, dates or ids: "
        "read them from tool results.\n\n"
        "You can call these tools: " + names + "\n\n"
        "POLICY:\n" + policy + "\n\n"
        "When you have finished the customer's request, say so clearly and include "
        "every number or reference the customer needs."
    )


_FENCE_RE = re.compile(r"```[ \t]*([A-Za-z0-9_-]*)[ \t]*\r?\n?(.*?)```", re.DOTALL)
_BARE_KEY_RE = re.compile(r'(?<=[{,])\s*([A-Za-z_][\w-]*)\s*:')
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")


def _escape_inner_quotes(text: str) -> str:
    """Escape quotes that appear unescaped inside a JSON string value."""
    out: list[str] = []
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if in_string:
            if escaped:
                out.append(char)
                escaped = False
                continue
            if char == "\\":
                out.append(char)
                escaped = True
                continue
            if char == '"':
                lookahead = index + 1
                while lookahead < len(text) and text[lookahead] in " \t\r\n":
                    lookahead += 1
                if lookahead >= len(text) or text[lookahead] in ",:}]":
                    in_string = False
                    out.append(char)
                else:
                    out.append('\\"')
            else:
                out.append(char)
        else:
            if char == '"':
                in_string = True
            out.append(char)
    return "".join(out)


def _repair_json_text(text: str) -> str:
    """Best-effort repair for the malformed JSON small local models emit."""
    repaired = text.strip()
    repaired = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", repaired)
    repaired = re.sub(r"\s*```$", "", repaired)
    repaired = (
        repaired.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )
    repaired = re.sub(r"\bTrue\b", "true", repaired)
    repaired = re.sub(r"\bFalse\b", "false", repaired)
    repaired = re.sub(r"\bNone\b", "null", repaired)
    repaired = _TRAILING_COMMA_RE.sub(r"\1", repaired)
    repaired = _BARE_KEY_RE.sub(r'"\1":', repaired)
    return _escape_inner_quotes(repaired)


def _loads_lenient(text: str) -> Any:
    """Parse JSON, repairing trailing commas, bare keys and unescaped quotes."""
    candidates = [text, _repair_json_text(text)]
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
    for candidate in candidates:
        try:
            return ast.literal_eval(candidate)
        except (SyntaxError, ValueError, TypeError):
            continue
    return None


def _balanced_spans(text: str) -> list[str]:
    """Return top-level balanced ``{...}``/``[...]`` spans embedded in prose."""
    spans: list[str] = []
    index = 0
    while index < len(text):
        if text[index] not in "{[":
            index += 1
            continue
        start = index
        stack: list[str] = []
        in_string = False
        escaped = False
        cursor = index
        complete = False
        while cursor < len(text):
            char = text[cursor]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char in "{[":
                stack.append(char)
            elif char in "}]":
                expected = "{" if char == "}" else "["
                if stack and stack[-1] == expected:
                    stack.pop()
                    if not stack:
                        spans.append(text[start : cursor + 1])
                        complete = True
                        break
            cursor += 1
        if complete:
            index = cursor + 1
        else:
            index = start + 1
    return spans


def _parse_args(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        parsed = _loads_lenient(value)
        if isinstance(parsed, dict):
            return parsed
    return {}


def _extract_calls(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        calls: list[dict[str, Any]] = []
        for item in data:
            calls.extend(_extract_calls(item))
        return calls
    if not isinstance(data, dict):
        return []

    nested = data.get("tool_calls")
    if isinstance(nested, list):
        return _extract_calls(nested)

    function = data.get("function")
    if isinstance(function, dict):
        name = function.get("name") or data.get("name")
        raw_args = function.get("arguments", function.get("args", {}))
        if name:
            return [{"name": str(name), "args": _parse_args(raw_args)}]

    name = data.get("tool") or data.get("name")
    if name:
        raw_args = data.get(
            "args",
            data.get("arguments", data.get("parameters", data.get("input", {}))),
        )
        return [{"name": str(name), "args": _parse_args(raw_args)}]
    return []


def parse_tool_calls(text: str) -> list[dict[str, Any]]:
    """Parse ReAct-style tool calls from a text reply.

    Accepts fenced (any language tag) or bare JSON objects/arrays with
    ``{"tool": ..., "args": ...}``, ``{"name": ..., "arguments": ...}``, or the
    OpenAI ``{"function": {...}}`` shape.  Common small-model breakage
    (trailing commas, bare keys, smart quotes, unescaped inner quotes) is
    repaired before giving up.  Returns ``[]`` when nothing parses.
    """
    if not text or not text.strip():
        return []

    primary: list[str] = [text.strip()]
    for match in _FENCE_RE.finditer(text):
        block = match.group(2).strip()
        if block:
            primary.append(block)

    for candidate in primary:
        calls = _extract_calls(_loads_lenient(candidate))
        if calls:
            return calls

    spans = _balanced_spans(text)
    if not spans:
        return []
    if len(spans) == 1:
        return _extract_calls(_loads_lenient(spans[0]))

    combined: list[dict[str, Any]] = []
    for span in spans:
        combined.extend(_extract_calls(_loads_lenient(span)))
    return combined


@dataclass
class MockAgent:
    """Deterministic offline agent.

    ``mode="perfect"`` replays the golden actions on the first turn and then
    reports the required outputs; ``mode="lazy"`` does nothing (used to test
    failure paths).  ``language`` localises the canned replies so that offline
    runs also exercise the language-fidelity metrics.
    """

    mode: str = "perfect"
    language: str = "english"
    _task: Task | None = None
    _done: bool = False
    _outputs: list[str] = field(default_factory=list)
    _stages: list[dict[str, Any]] = field(default_factory=list)
    _stage_idx: int = 0

    def reset(self, task: Task) -> None:
        self._task = task
        self._done = False
        self._outputs = list(task.required_outputs)
        self._stages = self._build_stages(task)
        self._stage_idx = 0

    def _build_stages(self, task: Task) -> list[dict[str, Any]]:
        """Split golden actions into dual-control stages.

        A stage is a maximal run of agent-executed actions; a client action
        starts a new stage and is guided with its keywords so the affordance
        user executes it on their own device.  For plain tasks this yields a
        single stage with every action, matching the pre-v3.5 behaviour.
        """
        stages: list[dict[str, Any]] = []
        calls: list[dict[str, Any]] = []
        guidance: list[str] = []
        for action in task.expected_actions:
            if getattr(action, "actor", "agent") == "user":
                if calls:
                    stages.append({"calls": calls, "guidance": guidance})
                    calls, guidance = [], []
                cues = getattr(action, "guidance_keywords", None)
                if not isinstance(cues, list):
                    cues = []
                cues = [*cues, action.tool]
                guidance.append(self._guidance_line(action.tool, cues))
                stages.append({"calls": [], "guidance": guidance})
                guidance = []
            else:
                calls.append({"name": action.tool, "args": dict(action.args)})
        if calls or guidance:
            stages.append({"calls": calls, "guidance": guidance})
        return stages

    def _guidance_line(self, tool: str, cues: list[str]) -> str:
        hint = cues[0] if cues else tool
        return {
            "bangla": f"অনুগ্রহ করে আপনার ফোনে এখন এটি করুন: {hint}।",
            "mixed": f"অনুগ্রহ করে আপনার ফোনে এখন এটি করুন: {hint}।",
            "banglish": f"apnar phone e ekhon eta koren: {hint}.",
            "english": f"Please do this now on your phone: {hint}.",
        }.get(self.language, f"Please do this now on your phone: {hint}.")

    def _checking(self) -> str:
        return {
            "bangla": "ঠিক আছে, আমি দেখে বলছি।",
            "banglish": "thik ache, ami check kore bolchi.",
            "mixed": "ঠিক আছে, ami check kore bolchi.",
            "english": "Let me check that for you.",
        }.get(self.language, "Let me check that for you.")

    def _done_line(self) -> str:
        return {
            "bangla": "হয়ে গেছে। ",
            "banglish": "hoye geche. ",
            "mixed": "হয়ে গেছে, done. ",
            "english": "Done. ",
        }.get(self.language, "Done. ")

    def act(self, history: list[dict[str, str]]) -> AgentReply:
        assert self._task is not None, "reset() must be called first"
        if self.mode == "lazy":
            return AgentReply(content="I cannot help with that.")
        if self._stages and self._stage_idx < len(self._stages):
            stage = self._stages[self._stage_idx]
            self._stage_idx += 1
            content = self._checking()
            for line in stage.get("guidance") or []:
                content = f"{content} {line}"
            return AgentReply(
                content=content,
                tool_calls=list(stage.get("calls") or []),
            )
        if self._stages and self._stage_idx >= len(self._stages):
            return AgentReply(content=self._render_outputs())
        if not self._done:
            self._done = True
            return AgentReply(
                content=self._checking(),
                tool_calls=[
                    {"name": a.tool, "args": dict(a.args)} for a in self._task.expected_actions
                    if getattr(a, "actor", "agent") == "agent"
                ]
                if self._stages == []
                else [],
            )
        return AgentReply(content=self._render_outputs())

    def _render_outputs(self) -> str:
        parts = []
        for needle in self._outputs:
            first = needle.split("||")[0]
            parts.append(first)
        return self._done_line() + ", ".join(parts) if parts else self._done_line().strip()


@dataclass
class NativeToolAgent:
    """Native function-calling loop."""

    model: ChatModel
    temperature: float = 0.0

    def system_prompt(self, domain_name: str, policy: str, tools: dict[str, ToolSpec]) -> str:
        return build_agent_system_prompt(domain_name, policy, tools)

    def act(
        self,
        history: list[dict[str, str]],
        system: str,
        tools: dict[str, ToolSpec],
        lang: str = "en",
    ) -> AgentReply:
        messages = [{"role": "system", "content": system}, *history]
        schemas = [t.openai_schema(lang=lang) for t in tools.values()]
        reply = self.model.complete(messages, tools=schemas, temperature=self.temperature)
        calls = []
        for call in reply.get("tool_calls", []) or []:
            fn = call.get("function", call)
            name = fn.get("name", "")
            args = _parse_args(fn.get("arguments", fn.get("args", {})))
            calls.append({"name": name, "args": args})
        return AgentReply(content=reply.get("content", "") or "", tool_calls=calls)


@dataclass
class ReActAgent:
    """Text-based ReAct loop (JSON tool calls in the reply)."""

    model: ChatModel
    temperature: float = 0.0

    def system_prompt(self, domain_name: str, policy: str, tools: dict[str, ToolSpec]) -> str:
        base = build_agent_system_prompt(domain_name, policy, tools)
        return (
            base + "\n\nTo call a tool, reply with JSON only: "
            '{"tool": "<name>", "args": {...}}. One call per reply. '
            "After the tool result arrives, continue."
        )

    def act(
        self,
        history: list[dict[str, str]],
        system: str,
        tools: dict[str, ToolSpec],
        lang: str = "en",
    ) -> AgentReply:
        messages = [{"role": "system", "content": system}, *history]
        reply = self.model.complete(messages, tools=None, temperature=self.temperature)
        content = reply.get("content", "") or ""
        return AgentReply(content=content, tool_calls=parse_tool_calls(content))


class ResponseCache:
    """In-memory (and optional disk) response cache keyed by model, prompt, tools, temp, trial."""

    def __init__(self, cache_dir: Path | None = None) -> None:
        self._store: dict[str, str] = {}
        self.cache_dir = cache_dir
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(
        model_id: str,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        trial_index: int = 0,
        namespace: str = "",
    ) -> str:
        payload = json.dumps(
            {
                "model_id": model_id,
                "messages": messages,
                "tools": tools or [],
                "temperature": float(temperature),
                "trial_index": int(trial_index),
                "namespace": namespace,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(
        self,
        model_id: str,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        trial_index: int = 0,
        namespace: str = "",
    ) -> str | None:
        k = self.key(
            model_id,
            messages,
            tools=tools,
            temperature=temperature,
            trial_index=trial_index,
            namespace=namespace,
        )
        value = self._store.get(k)
        if value is None and self.cache_dir is not None:
            disk_path = self.cache_dir / f"{k}.json"
            if disk_path.exists():
                try:
                    value = disk_path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    value = None
                if value is not None:
                    self._store[k] = value
        if value is None:
            self.misses += 1
        else:
            self.hits += 1
        return value

    def put(
        self,
        model_id: str,
        messages: list[dict[str, Any]],
        value: str,
        *,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        trial_index: int = 0,
        namespace: str = "",
    ) -> None:
        k = self.key(
            model_id,
            messages,
            tools=tools,
            temperature=temperature,
            trial_index=trial_index,
            namespace=namespace,
        )
        self._store[k] = value
        if self.cache_dir is not None:
            disk_path = self.cache_dir / f"{k}.json"
            tmp = disk_path.with_name(f".{disk_path.name}.tmp-{os.getpid()}")
            try:
                tmp.write_text(value, encoding="utf-8")
                os.replace(tmp, disk_path)
            except OSError as exc:  # a read-only cache must not kill a run
                logger.warning(
                    "response_cache_write_failed",
                    extra={"cache_dir": str(self.cache_dir), "error": str(exc)},
                )
            finally:
                if tmp.exists():
                    tmp.unlink(missing_ok=True)


class CachedChatModel:
    """Wrap a ChatModel with the response cache (isolated per trial_index)."""

    def __init__(
        self,
        inner: ChatModel,
        cache: ResponseCache | None = None,
        *,
        trial_index: int = 0,
        namespace: str = "",
    ) -> None:
        self.inner = inner
        self.cache = cache or ResponseCache()
        self.model_id = getattr(inner, "model_id", "unknown")
        self.trial_index = trial_index
        self.namespace = namespace

    def set_trial(self, trial_index: int, namespace: str = "") -> None:
        self.trial_index = trial_index
        self.namespace = namespace

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        cached = self.cache.get(
            self.model_id,
            messages,
            tools=tools,
            temperature=temperature,
            trial_index=self.trial_index,
            namespace=self.namespace,
        )
        if cached is not None:
            try:
                parsed = json.loads(cached)
            except (json.JSONDecodeError, TypeError, ValueError):
                logger.warning(
                    "response_cache_corrupt_entry",
                    extra={"model_id": self.model_id, "trial_index": self.trial_index},
                )
            else:
                if isinstance(parsed, dict):
                    return parsed
        reply = self.inner.complete(messages, tools=tools, temperature=temperature)
        self.cache.put(
            self.model_id,
            messages,
            json.dumps(reply, ensure_ascii=False),
            tools=tools,
            temperature=temperature,
            trial_index=self.trial_index,
            namespace=self.namespace,
        )
        return reply


def _is_daily_quota_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        marker in msg
        for marker in (
            "per day",
            "per_day",
            "daily",
            "rpd",
            "tpd",
            "requests per day",
            "tokens per day",
            "generaterequestsperday",
            "requestsperday",
            "exceeded your current quota",
            "quota exceeded for quota metric",
        )
    )


def _daily_resume_hint(model_id: str) -> str:
    low = model_id.lower()
    if low.startswith("gemini/"):
        return "Gemini daily quota exhausted; progress saved. Resume after midnight PT (2 pm Dhaka time)."
    if low.startswith("groq/"):
        return "Groq daily quota (RPD/TPD) exhausted; progress saved. Resume after the 24h rolling window resets."
    return "Daily quota exhausted; progress saved. Resume after the provider's daily quota resets."


class DailyQuotaExhausted(RuntimeError):
    """Raised when a provider reports daily-quota (RPD/TPD) exhaustion."""

    def __init__(self, message: str, *, resume_hint: str = "") -> None:
        super().__init__(message)
        self.resume_hint = resume_hint


def _extract_retry_after(exc: Exception) -> float | None:
    headers = getattr(exc, "headers", None)
    resp = getattr(exc, "response", None)
    if not headers and resp is not None:
        headers = getattr(resp, "headers", None)
    if isinstance(headers, dict):
        raw = headers.get("retry-after") or headers.get("Retry-After")
        if raw is not None:
            try:
                val = float(raw)
                return val if val > 0 else None
            except (TypeError, ValueError):
                return None
    return None


def _is_rate_limit_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    status = getattr(exc, "status_code", None)
    return status == 429 or "ratelimit" in name or "429" in msg or "rate limit" in msg


def _is_transient_error(exc: Exception) -> bool:
    """Connection, timeout and 5xx failures that are safe to retry."""
    status = getattr(exc, "status_code", None)
    if status in {408, 409, 425, 500, 502, 503, 504}:
        return True
    name = type(exc).__name__.lower()
    if any(
        marker in name
        for marker in ("connection", "timeout", "serviceunavailable", "internalserver")
    ):
        return True
    msg = str(exc).lower()
    return any(
        marker in msg
        for marker in (
            "connection refused",
            "connection reset",
            "connection error",
            "timed out",
            "timeout",
            "temporarily unavailable",
            "service unavailable",
            "server error",
            "bad gateway",
            "gateway timeout",
            "model is loading",
            "502",
            "503",
            "504",
        )
    )


def _response_message(response: Any) -> Any | None:
    choices = getattr(response, "choices", None) or []
    if not choices:
        return None
    return getattr(choices[0], "message", None)


def _coerce_content(content: Any) -> str:
    """Normalize provider content (str or a list of text parts) to text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                parts.append(str(part.get("text") or part.get("content") or ""))
            else:
                parts.append(str(getattr(part, "text", "") or ""))
        return "".join(parts).strip()
    return str(content)


def default_request_timeout_s() -> float:
    raw = os.environ.get("BANGLATAU_REQUEST_TIMEOUT_S")
    return float(raw) if raw else 120.0


def default_max_total_wait_s() -> float:
    raw = os.environ.get("BANGLATAU_MAX_WAIT_S")
    return float(raw) if raw else 300.0


DEFAULT_OLLAMA_NUM_CTX = 16384


def is_ollama_model(model_id: str) -> bool:
    """Return True when ``model_id`` targets a local Ollama endpoint via LiteLLM."""
    return model_id.startswith(("ollama/", "ollama_chat/"))


def default_ollama_num_ctx() -> int:
    """Default Ollama context window, overridable via ``BANGLATAU_OLLAMA_NUM_CTX``."""
    raw = os.environ.get("BANGLATAU_OLLAMA_NUM_CTX")
    if not raw:
        return DEFAULT_OLLAMA_NUM_CTX
    value = int(raw)
    if value < DEFAULT_OLLAMA_NUM_CTX:
        raise ValueError(
            f"BANGLATAU_OLLAMA_NUM_CTX must be >= {DEFAULT_OLLAMA_NUM_CTX}, got {value}"
        )
    return value


def estimate_prompt_tokens(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
) -> int:
    """Conservative offline estimate of prompt tokens for context-overflow warnings."""
    payload = json.dumps({"messages": messages, "tools": tools or []}, ensure_ascii=False)
    return max(1, len(payload) // 3)


def ollama_model_digest(model_id: str) -> str | None:
    """Return the local Ollama model digest (ID) from ``ollama list``, or None."""
    if not is_ollama_model(model_id):
        return None
    tag = model_id.split("/", 1)[1]
    ollama_bin = shutil.which("ollama") or os.path.expanduser("~/.local/bin/ollama")
    if not ollama_bin or not os.path.exists(ollama_bin):
        return None
    try:
        proc = subprocess.run(
            [ollama_bin, "list"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    candidates = {tag}
    if ":" not in tag:
        candidates.add(f"{tag}:latest")
    for line in proc.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[0] in candidates:
            return parts[1]
    return None


class LiteLLMModel:
    """Adapter for LiteLLM (imported lazily; never used in CI)."""

    def __init__(
        self,
        model_id: str,
        api_key: str | None = None,
        *,
        max_retries: int = 8,
        base_backoff_s: float = 2.0,
        max_total_wait_s: float | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        seed: int = 0,
        num_ctx: int | None = None,
        thinking_mode: str = "off",
        request_timeout_s: float | None = None,
        empty_retries: int = 2,
    ) -> None:
        self.model_id = model_id
        self.api_key = api_key
        self.max_retries = max_retries
        self.base_backoff_s = base_backoff_s
        self.max_total_wait_s = (
            default_max_total_wait_s() if max_total_wait_s is None else max_total_wait_s
        )
        self.request_timeout_s = (
            default_request_timeout_s() if request_timeout_s is None else request_timeout_s
        )
        self.empty_retries = max(0, empty_retries)
        self._sleep = sleep_fn
        self._rng = random.Random(seed)
        self.total_cost_usd = 0.0
        self.rate_limit_count = 0
        self.num_ctx = default_ollama_num_ctx() if num_ctx is None else num_ctx
        if is_ollama_model(model_id) and self.num_ctx < DEFAULT_OLLAMA_NUM_CTX:
            raise ValueError(
                f"Ollama num_ctx must be >= {DEFAULT_OLLAMA_NUM_CTX}, got {self.num_ctx}"
            )
        if thinking_mode not in ("off", "on"):
            raise ValueError(f"thinking_mode must be 'off' or 'on', got {thinking_mode!r}")
        self.thinking_mode = thinking_mode

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        try:
            import litellm
        except ImportError as exc:  # pragma: no cover - optional extra
            raise RuntimeError(
                "LiteLLM is not installed. Install the extra: pip install 'banglatau[litellm]'"
            ) from exc

        kwargs: dict[str, Any] = {
            "model": self.model_id,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools
        if self.api_key:
            kwargs["api_key"] = self.api_key
        if is_ollama_model(self.model_id):
            estimated_tokens = estimate_prompt_tokens(messages, tools)
            if estimated_tokens > self.num_ctx:
                warnings.warn(
                    f"Estimated prompt tokens ({estimated_tokens}) exceed Ollama num_ctx "
                    f"({self.num_ctx}) for {self.model_id}; policy or tool schemas may be truncated.",
                    RuntimeWarning,
                    stacklevel=2,
                )
            kwargs["num_ctx"] = self.num_ctx
            kwargs["reasoning_effort"] = "none" if self.thinking_mode == "off" else "medium"

        if self.request_timeout_s and self.request_timeout_s > 0:
            kwargs["timeout"] = self.request_timeout_s

        waited = 0.0
        rate_attempts = 0
        transient_attempts = 0
        empty_attempts = 0
        while True:
            try:
                response: Any = litellm.completion(**kwargs)
            except Exception as exc:
                if _is_daily_quota_error(exc):
                    raise DailyQuotaExhausted(
                        f"daily quota exhausted for {self.model_id}: {exc}",
                        resume_hint=_daily_resume_hint(self.model_id),
                    ) from exc
                if _is_rate_limit_error(exc):
                    self.rate_limit_count += 1
                    rate_attempts += 1
                    if rate_attempts > self.max_retries:
                        raise RateLimitExhausted(
                            f"429 rate limit exhausted after {self.max_retries} retries "
                            f"for {self.model_id}"
                        ) from exc
                    retry_after = _extract_retry_after(exc)
                    delay = (
                        retry_after
                        if retry_after is not None
                        else (
                            self.base_backoff_s * (2 ** (rate_attempts - 1))
                            + self._rng.uniform(0.0, 0.5 * self.base_backoff_s)
                        )
                    )
                    remaining = self.max_total_wait_s - waited
                    if remaining <= 0:
                        raise RateLimitExhausted(
                            f"429 max total wait ({self.max_total_wait_s}s) exceeded "
                            f"for {self.model_id}"
                        ) from exc
                    delay = min(delay, remaining)
                    logger.warning(
                        "model_rate_limit_retry",
                        extra={
                            "model_id": self.model_id,
                            "attempt": rate_attempts,
                            "delay_s": round(delay, 2),
                        },
                    )
                    self._sleep(delay)
                    waited += delay
                    continue
                if _is_transient_error(exc):
                    transient_attempts += 1
                    if transient_attempts > self.max_retries:
                        raise TransientModelError(
                            f"transient model failure exhausted after {self.max_retries} "
                            f"retries for {self.model_id}: {exc}"
                        ) from exc
                    delay = self.base_backoff_s * (2 ** (transient_attempts - 1))
                    delay += self._rng.uniform(0.0, 0.5 * self.base_backoff_s)
                    remaining = self.max_total_wait_s - waited
                    if remaining <= 0:
                        raise TransientModelError(
                            f"transient max total wait ({self.max_total_wait_s}s) exceeded "
                            f"for {self.model_id}: {exc}"
                        ) from exc
                    delay = min(delay, remaining)
                    logger.warning(
                        "model_transient_retry",
                        extra={
                            "model_id": self.model_id,
                            "attempt": transient_attempts,
                            "delay_s": round(delay, 2),
                            "error_type": type(exc).__name__,
                        },
                    )
                    self._sleep(delay)
                    waited += delay
                    continue
                raise

            message = _response_message(response)
            content = _coerce_content(getattr(message, "content", None) if message else None)
            raw_tool_calls = getattr(message, "tool_calls", None) if message else None
            if content.strip() or raw_tool_calls:
                break

            empty_attempts += 1
            if empty_attempts > self.empty_retries:
                logger.warning(
                    "model_empty_response_exhausted",
                    extra={
                        "model_id": self.model_id,
                        "attempts": empty_attempts,
                    },
                )
                break
            delay = min(self.base_backoff_s, 5.0)
            logger.warning(
                "model_empty_response_retry",
                extra={"model_id": self.model_id, "attempt": empty_attempts},
            )
            self._sleep(delay)

        hidden = getattr(response, "_hidden_params", None) or {}
        cost = float(hidden.get("response_cost", 0.0) or 0.0)
        self.total_cost_usd += cost
        tool_calls = []
        for call in getattr(message, "tool_calls", None) or []:
            function = getattr(call, "function", None)
            tool_calls.append(
                {
                    "function": {
                        "name": getattr(function, "name", None),
                        "arguments": getattr(function, "arguments", None) or "{}",
                    }
                }
            )
        return {"content": content, "tool_calls": tool_calls}
