"""Agents: native function calling, ReAct, and a deterministic mock.

The real strategies speak to any tool-calling model through a ``ChatModel``.
The mock agent exists so the whole runner can be exercised offline (CI, demos,
and the ``--dry-run`` flag) without an API key: it replays the task's golden
actions and then states the required outputs.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import subprocess
import threading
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
    "ServerError",
    "build_agent_system_prompt",
    "parse_tool_calls",
]


class RateLimitExhausted(RuntimeError):
    """Raised when per-minute 429 / rate-limit retries are exhausted."""


class ServerError(RuntimeError):
    """Raised when transient 5xx / connection errors survive all retries.

    Treated exactly like :class:`RateLimitExhausted` by the runner: the
    episode is labeled ``infra_error`` instead of counting as a model failure.
    """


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


def parse_tool_calls(text: str) -> list[dict[str, Any]]:
    """Parse ReAct-style tool calls from a text reply.

    Accepts a fenced or bare JSON object/array with ``{"tool": ..., "args": ...}``
    entries.  Returns ``[]`` when nothing parses.
    """
    candidates: list[str] = []
    stripped = text.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        candidates.append(stripped)
    for block in text.split("```"):
        block = block.strip()
        if block.startswith("json"):
            block = block[4:].strip()
        if block.startswith("{") or block.startswith("["):
            candidates.append(block)
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        calls = []
        for item in items:
            if isinstance(item, dict) and "tool" in item:
                calls.append({"name": item["tool"], "args": item.get("args", {})})
        if calls:
            return calls
    return []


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

    def reset(self, task: Task) -> None:
        self._task = task
        self._done = False
        self._outputs = list(task.required_outputs)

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
        if not self._done:
            self._done = True
            return AgentReply(
                content=self._checking(),
                tool_calls=[
                    {"name": a.tool, "args": dict(a.args)} for a in self._task.expected_actions
                ],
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
            args = fn.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            call_dict: dict[str, Any] = {"name": fn.get("name", ""), "args": args}
            if call.get("id"):
                call_dict["id"] = call["id"]
            calls.append(call_dict)
        return AgentReply(content=reply.get("content", "") or "", tool_calls=calls)


@dataclass
class ReActAgent:
    """Text-based ReAct loop (JSON tool calls in the reply)."""

    model: ChatModel
    temperature: float = 0.0

    def system_prompt(self, domain_name: str, policy: str, tools: dict[str, ToolSpec]) -> str:
        base = build_agent_system_prompt(domain_name, policy, tools)
        return (
            base
            + "\n\nTo call a tool, reply with JSON only: "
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
        # Guarded so concurrent workers (run_suite --workers > 1) can share one cache.
        self._lock = threading.Lock()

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
        with self._lock:
            value = self._store.get(k)
            if value is None and self.cache_dir is not None:
                disk_path = self.cache_dir / f"{k}.json"
                if disk_path.exists():
                    value = disk_path.read_text(encoding="utf-8")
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
        with self._lock:
            self._store[k] = value
        if self.cache_dir is not None:
            (self.cache_dir / f"{k}.json").write_text(value, encoding="utf-8")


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
            return json.loads(cached)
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


class EmptyReasoningContentError(RuntimeError):
    """Raised when a model returns empty content alongside non-empty reasoning."""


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


def _is_transient_server_error(exc: Exception) -> bool:
    """5xx responses, truncated/EOF connections and provider outages.

    These are retryable infra failures, not model failures — Ollama in
    particular can 500 (or drop the connection) under concurrent local load.
    """
    if isinstance(exc, (RateLimitExhausted, ServerError)):
        return False
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and 500 <= status <= 599:
        return True
    if "internalservererror" in name or "serviceunavailable" in name or "badgateway" in name:
        return True
    markers = (
        "internal server error",
        "service unavailable",
        "bad gateway",
        "server error '5",
        "connection reset",
        "connection aborted",
        "connection refused",
        "eof occurred",
        '": eof"',
        "post \"http",
    )
    return any(m in msg for m in markers)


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
    ) -> None:
        self.model_id = model_id
        self.api_key = api_key
        self.max_retries = max_retries
        self.base_backoff_s = base_backoff_s
        self.max_total_wait_s = (
            default_max_total_wait_s() if max_total_wait_s is None else max_total_wait_s
        )
        self._sleep = sleep_fn
        self._rng = random.Random(seed)
        self.total_cost_usd = 0.0
        self.rate_limit_count = 0
        self.server_error_count = 0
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

        response: Any = None
        waited = 0.0
        for attempt in range(self.max_retries + 1):
            try:
                response = litellm.completion(**kwargs)
                break
            except Exception as exc:
                if _is_daily_quota_error(exc):
                    raise DailyQuotaExhausted(
                        f"daily quota exhausted for {self.model_id}: {exc}",
                        resume_hint=_daily_resume_hint(self.model_id),
                    ) from exc
                if _is_transient_server_error(exc) and not _is_rate_limit_error(exc):
                    # 5xx / dropped connections: same backoff schedule as 429s.
                    self.server_error_count += 1
                    if attempt >= self.max_retries:
                        raise ServerError(
                            f"server error after {self.max_retries} retries for {self.model_id}: {exc}"
                        ) from exc
                    delay = (
                        self.base_backoff_s * (2**attempt)
                        + self._rng.uniform(0.0, 0.5 * self.base_backoff_s)
                    )
                    remaining = self.max_total_wait_s - waited
                    if remaining <= 0:
                        raise ServerError(
                            f"server-error retry max total wait ({self.max_total_wait_s}s) "
                            f"exceeded for {self.model_id}"
                        ) from exc
                    delay = min(delay, remaining)
                    self._sleep(delay)
                    waited += delay
                    continue
                if not _is_rate_limit_error(exc):
                    raise
                self.rate_limit_count += 1
                if attempt >= self.max_retries:
                    raise RateLimitExhausted(
                        f"429 rate limit exhausted after {self.max_retries} retries for {self.model_id}"
                    ) from exc
                retry_after = _extract_retry_after(exc)
                delay = (
                    retry_after
                    if retry_after is not None
                    else (self.base_backoff_s * (2**attempt) + self._rng.uniform(0.0, 0.5 * self.base_backoff_s))
                )
                remaining = self.max_total_wait_s - waited
                if remaining <= 0:
                    raise RateLimitExhausted(
                        f"429 max total wait ({self.max_total_wait_s}s) exceeded for {self.model_id}"
                    ) from exc
                delay = min(delay, remaining)
                self._sleep(delay)
                waited += delay

        message = response.choices[0].message
        cost = float(getattr(response, "_hidden_params", {}).get("response_cost", 0.0) or 0.0)
        self.total_cost_usd += cost
        tool_calls = []
        for call in getattr(message, "tool_calls", None) or []:
            call_entry: dict[str, Any] = {
                "function": {
                    "name": call.function.name,
                    "arguments": call.function.arguments,
                }
            }
            call_id = getattr(call, "id", None)
            if call_id:
                call_entry["id"] = call_id
            tool_calls.append(call_entry)
        content = message.content or ""
        reasoning = (
            getattr(message, "reasoning_content", None)
            or getattr(message, "reasoning", None)
            or ""
        )
        if not content.strip() and not tool_calls and str(reasoning).strip():
            raise EmptyReasoningContentError(
                f"Model {self.model_id} returned empty content with non-empty reasoning"
            )
        return {"content": content, "tool_calls": tool_calls}
