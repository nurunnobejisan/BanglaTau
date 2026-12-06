"""OpenAI-compatible HTTP endpoint adapter (vLLM, Ollama /v1, LM Studio, TGI)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from banglatau.agent import (
    AgentReply,
    InfraTimeoutError,
    MalformedProviderResponseError,
    NativeToolAgent,
    RateLimitExhausted,
    ReActAgent,
)
from banglatau.conditions import Condition
from banglatau.domains import Domain
from banglatau.schema import Task

__all__ = ["OpenAIHTTPAdapter", "OpenAIHTTPChatModel"]


@dataclass
class OpenAIHTTPChatModel:
    """``ChatModel`` talking directly to any OpenAI-compatible ``/chat/completions`` URL."""

    model_id: str
    base_url: str = "http://127.0.0.1:11434/v1"
    api_key: str | None = None
    timeout_s: float = 120.0
    total_cost_usd: float = 0.0
    total_tokens: int = 0

    def _endpoint(self) -> str:
        base = self.base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model_id,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools

        headers = {"Content-Type": "application/json"}
        token = self.api_key or os.environ.get("OPENAI_API_KEY")
        if token:
            headers["Authorization"] = f"Bearer {token}"

        req = urllib.request.Request(
            self._endpoint(),
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8")
        except TimeoutError as exc:
            raise InfraTimeoutError(f"OpenAI HTTP timeout calling {self._endpoint()}") from exc
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise RateLimitExhausted(f"HTTP 429 from {self._endpoint()}") from exc
            if exc.code in {408, 504}:
                raise InfraTimeoutError(f"HTTP {exc.code} from {self._endpoint()}") from exc
            raise MalformedProviderResponseError(
                f"HTTP {exc.code} from {self._endpoint()}: {exc.reason}"
            ) from exc
        except Exception as exc:
            raise InfraTimeoutError(f"HTTP error calling {self._endpoint()}: {exc}") from exc

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise MalformedProviderResponseError(f"invalid JSON from {self._endpoint()}") from exc

        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise MalformedProviderResponseError("missing choices in OpenAI HTTP response")
        msg = choices[0].get("message")
        if not isinstance(msg, dict):
            raise MalformedProviderResponseError("missing message in OpenAI HTTP choice")

        usage = data.get("usage") or {}
        self.total_tokens += int(usage.get("total_tokens", 0) or 0)

        parsed_calls: list[dict[str, Any]] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", {})
            if isinstance(raw_args, str):
                try:
                    args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    args = {}
            elif isinstance(raw_args, dict):
                args = raw_args
            else:
                args = {}
            parsed_calls.append({"name": fn.get("name", ""), "arguments": args})

        return {
            "content": msg.get("content") or "",
            "tool_calls": parsed_calls,
        }


@dataclass
class OpenAIHTTPAdapter:
    """``AgentAdapter`` for local or remote OpenAI-compatible HTTP endpoints."""

    model: OpenAIHTTPChatModel
    domain: Domain
    condition: Condition
    strategy: str = "native"
    _task: Task | None = field(default=None, init=False, repr=False)

    def reset(self, task: Task) -> None:
        self._task = task

    def act(self, history: list[dict[str, str]]) -> AgentReply:
        policy = (
            self.domain.policy_bn
            if self.condition.policy_lang == "bn"
            else self.domain.policy_en
        )
        impl: ReActAgent | NativeToolAgent = (
            ReActAgent(model=self.model)
            if self.strategy == "react"
            else NativeToolAgent(model=self.model)
        )
        system = impl.system_prompt(self.domain.name, policy, self.domain.tools)
        return impl.act(history, system, self.domain.tools, lang=self.condition.tool_desc_lang)
