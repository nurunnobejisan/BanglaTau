"""Unified adapter protocol for plugging external agent stacks into BanglaTau."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from banglatau.agent import AgentReply
from banglatau.schema import Task

__all__ = ["AgentAdapter"]


@runtime_checkable
class AgentAdapter(Protocol):
    """Protocol satisfied by every BanglaTau agent adapter."""

    def reset(self, task: Task) -> None: ...

    def act(self, history: list[dict[str, str]]) -> AgentReply: ...
