"""The affordance user: a simulated citizen who executes client-side tools.

BanglaTau-Dual (v3.5) models a Dec-POMDP in which the *agent* controls backend
tools and the *user* controls their own device: entering an OTP they received,
uploading a scanned document, paying by QR, confirming a biometric slot.  The
agent cannot execute user tools; it can only *guide*.

:class:`AffordanceUser` implements the user's side of that contract:

* it wraps any base simulator (mock or LLM) and stays fully deterministic;
* it watches the agent's latest message for the ``guidance_keywords`` of the
  next expected client action and executes that action through a callback the
  runner provides;
* it answers with a short in-character confirmation so the conversation keeps
  flowing, and surfaces tool errors honestly.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from banglatau.realism import BanglaRealismEngine, RealismProfile
from banglatau.schema import ClientAction, Task
from banglatau.simulator import Simulator

__all__ = ["AffordanceOutcome", "AffordanceUser", "ClientToolExecutor"]

ClientToolExecutor = Callable[[str, dict[str, Any]], "AffordanceOutcome"]

_CONFIRMATIONS = {
    "bangla": "আচ্ছা, আমার ফোনে করে দিলাম।",
    "mixed": "আচ্ছা, আমার ফোনে করে দিলাম।",
    "banglish": "thik ache, apnar phone e kore dilam.",
    "english": "Okay, I did it on my phone.",
}


@dataclass(frozen=True)
class AffordanceOutcome:
    """Result of one client-side tool execution (or guidance failure)."""

    tool: str
    ok: bool
    observation: str
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"tool": self.tool, "ok": self.ok, "observation": self.observation, "error": self.error}


@dataclass
class AffordanceUser(Simulator):
    """Dual-control user: guides-free wrapper that executes client tools."""

    base: Simulator
    client_actions: list[ClientAction] = field(default_factory=list)
    executor: ClientToolExecutor | None = None
    engine: BanglaRealismEngine = field(default_factory=BanglaRealismEngine)
    executed: list[AffordanceOutcome] = field(default_factory=list)
    _profile: RealismProfile | None = None
    _guided_marker: int = -1

    def reset(self, task: Task, profile: RealismProfile) -> None:
        self.base.reset(task, profile)
        self.client_actions = list(task.expected_client_actions)
        self.executed = []
        self._profile = profile
        self._guided_marker = -1

    # -- affordance logic -------------------------------------------------
    def _latest_agent_text(self, history: list[dict[str, str]]) -> str:
        for message in reversed(history):
            if message.get("role") == "assistant" and message.get("content"):
                return str(message["content"])
        return ""

    def _assistant_count(self, history: list[dict[str, str]]) -> int:
        return sum(1 for m in history if m.get("role") == "assistant")

    def pending(self) -> ClientAction | None:
        done = {o.tool for o in self.executed}
        for action in self.client_actions:
            if action.tool not in done:
                return action
        return None

    def _guidance_matches(self, action: ClientAction, agent_text: str) -> bool:
        if not agent_text:
            return False
        lowered = agent_text.lower()
        keywords = [k.lower() for k in action.guidance_keywords]
        if not keywords:
            keywords = [action.tool.lower()]
        # The tool name itself is always an accepted guidance cue; a natural
        # language keyword also works so real agents are not forced to name tools.
        return any(k in lowered for k in keywords) or action.tool.lower() in lowered

    def maybe_execute(self, history: list[dict[str, str]]) -> AffordanceOutcome | None:
        """Execute the next pending client action if the agent guided it."""
        action = self.pending()
        if action is None or self.executor is None:
            return None
        marker = self._assistant_count(history)
        if marker == self._guided_marker:
            return None  # one execution per agent message, in golden order
        agent_text = self._latest_agent_text(history)
        if not self._guidance_matches(action, agent_text):
            return None
        outcome = self.executor(action.tool, dict(action.args))
        self.executed.append(outcome)
        self._guided_marker = marker
        return outcome

    def guidance_missing(self) -> list[str]:
        """Client tools the agent never guided (dual-judge input)."""
        done = {o.tool for o in self.executed}
        return [a.tool for a in self.client_actions if a.tool not in done]

    # -- Simulator protocol ------------------------------------------------
    def respond(self, history: list[dict[str, str]]) -> str:
        outcome = self.maybe_execute(history)
        base_reply = self.base.respond(history)
        if outcome is None:
            return base_reply
        status = "done" if outcome.ok else f"error: {outcome.error}"
        confirm = _CONFIRMATIONS.get(
            self._profile.script if self._profile else "english",
            _CONFIRMATIONS["english"],
        )
        return f"[{outcome.tool}: {status}] {confirm}"
