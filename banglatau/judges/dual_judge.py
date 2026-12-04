"""Decoupled error attribution for dual-control episodes (BanglaTau-Dual).

A failed dual-control episode is attributed to exactly one bucket:

``backend_tool_error``
    The agent queried the wrong record, used wrong arguments, violated policy,
    or never performed the required backend mutation.

``user_guidance_communication_error``
    The backend work succeeded, but the agent's Bangla/Banglish instructions
    were too vague, wrong-order, or archaic for the simulated user to execute a
    client-side tool.

``coordination_deadlock``
    The agent repeatedly asked the user to act before unlocking a prerequisite
    backend flag (or looped on the same tool call).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from banglatau.judges.judges import JudgeVerdict, evaluate_episode
from banglatau.schema import Task
from banglatau.scoring import Episode, ScoreResult, score_episode

__all__ = [
    "Attribution",
    "AttributionResult",
    "attribute_episode",
    "summarize_attributions",
]


class Attribution(StrEnum):
    BACKEND_TOOL_ERROR = "backend_tool_error"
    USER_GUIDANCE_COMMUNICATION_ERROR = "user_guidance_communication_error"
    COORDINATION_DEADLOCK = "coordination_deadlock"


@dataclass(frozen=True)
class AttributionResult:
    task_id: str
    attribution: Attribution | None
    reasons: tuple[str, ...] = ()
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "attribution": self.attribution.value if self.attribution else None,
            "reasons": list(self.reasons),
            "detail": self.detail,
        }


def _executed_names(episode: Episode) -> list[str]:
    return [c.name for c in episode.tool_calls if c.error is None]


def _expected_backend_names(task: Task) -> list[str]:
    return [
        a.tool
        for a in task.expected_actions
        if getattr(a, "actor", "agent") == "agent"
    ]


def _client_actions(episode: Episode) -> list[Any]:
    return list(getattr(episode, "client_actions", []) or [])


def _expected_client_tools(task: Task) -> list[str]:
    return [c.tool for c in getattr(task, "expected_client_actions", []) or []]


def _guidance_missing(task: Task, episode: Episode) -> bool:
    """True when the agent never included *any* expected client-action cues."""
    return not _any_client_guided(task, episode)


def _any_client_guided(task: Task, episode: Episode) -> bool:
    """True when at least one expected client action was cued in the agent text."""
    text = episode.agent_text().lower()
    for action in getattr(task, "expected_client_actions", []) or []:
        cues = [cue.lower() for cue in getattr(action, "guidance_keywords", []) or []]
        if cues and any(cue in text for cue in cues):
            return True
        if action.tool.lower() in text:
            return True
    return False


def _backend_incomplete(task: Task, episode: Episode) -> bool:
    expected = _expected_backend_names(task)
    called = _executed_names(episode)
    return any(tool not in called for tool in expected)


def _has_tool_error(episode: Episode) -> bool:
    return any(c.error is not None for c in episode.tool_calls)


def _repeated_calls(episode: Episode) -> list[str]:
    counts = Counter(f"{c.name}:{sorted(c.args.items())}" for c in episode.tool_calls)
    return [key.split(":", 1)[0] for key, count in counts.items() if count >= 2]


def attribute_episode(
    task: Task,
    episode: Episode,
    *,
    condition_id: str | None = None,
    verdict: JudgeVerdict | None = None,
    score: ScoreResult | None = None,
) -> AttributionResult:
    """Attribute a failed episode, or return ``None`` for a passing episode.

    Bucket semantics (exactly one per failed episode):

    * ``backend_tool_error`` — backend work is wrong or incomplete and the
      agent never guided the citizen for the pending client actions, or tools
      errored / forbidden tools were called.
    * ``user_guidance_communication_error`` — backend work is complete but the
      agent's Bangla/Banglish guidance never triggered the client-side actions.
    * ``coordination_deadlock`` — the agent guided the citizen before unlocking
      the backend prerequisites, or looped on the same call.
    """
    verdict = verdict or evaluate_episode(task, episode, condition_id=condition_id)
    score = score or score_episode(task, episode)
    if verdict.reward == 1:
        return AttributionResult(task_id=task.id, attribution=None)

    reasons: list[str] = []
    expected_clients = _expected_client_tools(task)
    executed_clients = [c.tool for c in _client_actions(episode)]
    missing_clients = [tool for tool in expected_clients if tool not in executed_clients]

    backend_incomplete = _backend_incomplete(task, episode)
    has_tool_error = _has_tool_error(episode)
    repeated = _repeated_calls(episode)
    guided_any = _any_client_guided(task, episode)

    if score.forbidden_called:
        reasons.append(f"forbidden:{','.join(score.forbidden_called)}")
    if has_tool_error:
        reasons.append("backend_tool_error")
    if backend_incomplete:
        reasons.append("backend_step_missing")
    if repeated:
        reasons.append(f"repeated_tool:{','.join(sorted(set(repeated)))}")
    if missing_clients:
        reasons.append(f"client_tools_not_executed:{','.join(missing_clients)}")

    if backend_incomplete:
        decision_tools = {"approve_application", "reject_application"}
        executed = set(_executed_names(episode))
        missing_backend = {t for t in _expected_backend_names(task) if t not in executed}
        attempted_decision = any(c.name in decision_tools for c in episode.tool_calls)
        if (
            missing_clients
            and missing_backend
            and set(missing_backend) <= decision_tools
            and attempted_decision
            and not guided_any
        ):
            # Prep work succeeded but the final decision failed on a citizen-side
            # precondition (fee unpaid, OTP unverified): the agent never guided
            # the citizen through the client tools that unlock it.
            reasons.append("guidance_keywords_missing")
            return AttributionResult(
                task_id=task.id,
                attribution=Attribution.USER_GUIDANCE_COMMUNICATION_ERROR,
                reasons=tuple(sorted(set(reasons))),
                detail={
                    "missing_client_tools": missing_clients,
                    "missing_backend_tools": sorted(missing_backend),
                },
            )
        if guided_any or repeated:
            reasons.append("client_action_before_backend_unlock")
            attribution = Attribution.COORDINATION_DEADLOCK
        else:
            attribution = Attribution.BACKEND_TOOL_ERROR
        return AttributionResult(
            task_id=task.id,
            attribution=attribution,
            reasons=tuple(sorted(set(reasons))),
            detail={
                "missing_client_tools": missing_clients,
                "missing_backend_tools": sorted(missing_backend),
            },
        )

    if missing_clients:
        if _guidance_missing(task, episode):
            reasons.append("guidance_keywords_missing")
        return AttributionResult(
            task_id=task.id,
            attribution=Attribution.USER_GUIDANCE_COMMUNICATION_ERROR,
            reasons=tuple(sorted(set(reasons))),
            detail={"missing_client_tools": missing_clients},
        )

    return AttributionResult(
        task_id=task.id,
        attribution=Attribution.BACKEND_TOOL_ERROR,
        reasons=tuple(sorted(set(reasons) or {"state_mismatch"})),
        detail={"final_db_hash": (episode.final_db or {}).get("__hash__")},
    )


def summarize_attributions(results: list[AttributionResult]) -> dict[str, Any]:
    """Aggregate per-model attribution counts for leaderboard export."""
    counts = {bucket.value: 0 for bucket in Attribution}
    failed = 0
    for result in results:
        if result.attribution is None:
            continue
        failed += 1
        counts[result.attribution.value] += 1
    return {
        "failed_episodes": failed,
        "counts": counts,
        "shares": {
            key: round(value / failed, 4) if failed else 0.0 for key, value in counts.items()
        },
    }
