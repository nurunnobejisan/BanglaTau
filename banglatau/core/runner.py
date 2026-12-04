"""Runner facade plus a small environment-driven episode loop.

The v2.1 :mod:`banglatau.runner` remains the canonical experiment runner.  This
module re-exports it and adds :class:`EpisodeRunner`, which is the plugin-based
loop used by v3.5 dual-control and v4.0 modality experiments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from banglatau.core.interfaces import EnvironmentController
from banglatau.hashing import db_hash
from banglatau.runner import (
    BudgetGuard,
    RunConfig,
    is_mock_agent,
    is_mock_simulator,
    make_agent,
    make_simulator,
    run_episode,
    run_experiment,
    run_trials,
    summarize_result,
)
from banglatau.scoring import Episode, ToolCall
from banglatau.simulator import DONE_TOKEN

__all__ = [
    "BudgetGuard",
    "EpisodeRunner",
    "RunConfig",
    "is_mock_agent",
    "is_mock_simulator",
    "make_agent",
    "make_simulator",
    "run_episode",
    "run_experiment",
    "run_trials",
    "summarize_result",
]


@dataclass
class EpisodeRunner:
    """A minimal, environment-agnostic loop for plugin benchmarks.

    ``agent`` must implement ``reset(task)`` and ``act(history)``; ``user`` must
    implement ``reset(task, profile)`` and ``respond(history)``.  Tool calls are
    executed by the environment, so the same loop works for single-domain,
    cross-domain, dual-control, and audio-transcribed episodes.
    """

    environment: EnvironmentController
    agent: Any
    user: Any
    max_steps: int = 30
    tool_log: list[ToolCall] = field(default_factory=list)

    def run(self, task: Any, *, profile: Any | None = None) -> Episode:
        db = self.environment.reset(task)
        transcript: list[dict[str, str]] = []
        self.tool_log = []
        self.agent.reset(task)
        if profile is not None:
            self.user.reset(task, profile)
        else:
            self.user.reset(task)

        user_message = str(self.user.respond(transcript))
        transcript.append({"role": "user", "content": user_message})
        if DONE_TOKEN in user_message:
            return Episode(task=task, transcript=transcript, tool_calls=self.tool_log, final_db=db)

        hit_step_limit = True
        for _ in range(self.max_steps):
            reply = self.agent.act(transcript)
            if getattr(reply, "content", None):
                transcript.append({"role": "assistant", "content": str(reply.content)})
            for call in getattr(reply, "tool_calls", []) or []:
                name = str(call.get("name", ""))
                args = dict(call.get("args") or {})
                before = db_hash(db)
                try:
                    result = self.environment.execute(name, args, actor="agent")
                except Exception as exc:  # surfaced to the agent, never raised
                    self.tool_log.append(
                        ToolCall(
                            name=name,
                            args=args,
                            error=str(exc),
                            before_hash=before,
                            after_hash=db_hash(self.environment.state()),
                        )
                    )
                    transcript.append({"role": "tool", "name": name, "content": f"Error: {exc}"})
                    continue
                after = db_hash(self.environment.state())
                self.tool_log.append(
                    ToolCall(
                        name=name,
                        args=args,
                        result=result,
                        before_hash=before,
                        after_hash=after,
                    )
                )
                transcript.append(
                    {"role": "tool", "name": name, "content": str(result)}
                )
            if not getattr(reply, "tool_calls", None):
                user_message = str(self.user.respond(transcript))
                transcript.append({"role": "user", "content": user_message})
                if DONE_TOKEN in user_message:
                    hit_step_limit = False
                    break
        return Episode(
            task=task,
            transcript=transcript,
            tool_calls=self.tool_log,
            final_db=self.environment.state(),
            hit_step_limit=hit_step_limit,
        )
