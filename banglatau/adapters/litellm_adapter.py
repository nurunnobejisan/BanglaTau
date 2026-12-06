"""LiteLLM / Ollama native & ReAct agent adapter."""

from __future__ import annotations

from dataclasses import dataclass, field

from banglatau.agent import AgentReply, ChatModel, NativeToolAgent, ReActAgent
from banglatau.conditions import Condition
from banglatau.domains import Domain
from banglatau.schema import Task

__all__ = ["LiteLLMAdapter"]


@dataclass
class LiteLLMAdapter:
    """Adapter wrapping a ``ChatModel`` (LiteLLM / Ollama) with Native or ReAct loop."""

    model: ChatModel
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
        tools = self.domain.tools
        if self.strategy == "react":
            impl: ReActAgent | NativeToolAgent = ReActAgent(model=self.model)
        else:
            impl = NativeToolAgent(model=self.model)
        system = impl.system_prompt(self.domain.name, policy, tools)
        return impl.act(history, system, tools, lang=self.condition.tool_desc_lang)
