"""Episode scoring: database state, required outputs, forbidden actions.

The reward is the τ-bench-style conjunction::

    reward = db_match AND outputs_ok AND NOT forbidden_called

plus a failure taxonomy that names *why* an episode failed, which the paper
reports and the leaderboard shows as a breakdown.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from banglatau.hashing import db_hash
from banglatau.realism.engine import address_form_of, detect_script
from banglatau.schema import Task

__all__ = [
    "Episode",
    "ScoreResult",
    "ToolCall",
    "failure_bucket",
    "failure_taxonomy",
    "match_required_outputs",
    "score_episode",
]

# Bump when reward semantics, the failure taxonomy or output normalisation
# change in a way that could move a score. Pinned in configs/baseline_v5.json.
SCORING_VERSION = "2.1.0"

INFRA_ERROR = "infra_error"
TASK_FAILURE = "task_failure"
FIDELITY_FAILURE = "fidelity_failure"
PASS = "pass"

# Best-effort language/simulator labels; every other failure is a task failure.
_FIDELITY_LABELS = frozenset({"address_violation", "wrong_language", "simulator_noncompliant"})


def failure_bucket(reward: int, failure_labels: list[str]) -> str:
    """Assign exactly one outcome bucket per trial, with documented precedence.

    ``infra_error`` always wins: a harness/transport failure voids the trial and
    is never a verdict about the model. A passing trial is ``pass``. Otherwise
    language/simulator violations are ``fidelity_failure``; all remaining
    (policy, tool, output, step-limit) failures are ``task_failure``.
    """
    labels = set(failure_labels or [])
    if INFRA_ERROR in labels:
        return INFRA_ERROR
    if reward == 1:
        return PASS
    if labels & _FIDELITY_LABELS:
        return FIDELITY_FAILURE
    return TASK_FAILURE

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None


@dataclass
class Episode:
    """One simulated conversation plus the state it left behind."""

    task: Task
    transcript: list[dict[str, str]] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    final_db: dict[str, Any] = field(default_factory=dict)
    expected_script: str | None = None
    hit_step_limit: bool = False
    budget_aborted: bool = False
    simulator_noncompliant: bool = False
    infra_error: bool = False
    # Populated when infra_error is True: timeout / reset / malformed payload.
    infra_error_reason: str | None = None

    def agent_text(self) -> str:
        return "\n".join(m["content"] for m in self.transcript if m.get("role") == "assistant")

    def user_text(self) -> str:
        return "\n".join(m["content"] for m in self.transcript if m.get("role") == "user")


@dataclass
class ScoreResult:
    task_id: str
    reward: int
    db_match: bool
    outputs_ok: bool
    forbidden_called: list[str]
    missing_outputs: list[str]
    failure_labels: list[str]
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "reward": self.reward,
            "db_match": self.db_match,
            "outputs_ok": self.outputs_ok,
            "forbidden_called": self.forbidden_called,
            "missing_outputs": self.missing_outputs,
            "failure_labels": self.failure_labels,
            "detail": self.detail,
        }


def _normalise(text: str) -> str:
    """Lowercase, normalise Bangla digits and collapse whitespace."""
    return re.sub(r"\s+", " ", text.translate(_BANGLA_DIGITS).lower()).strip()


def match_required_outputs(required: list[str], agent_text: str) -> list[str]:
    """Return the required outputs that are *missing* from ``agent_text``.

    A required output may list alternatives with ``||`` (e.g.
    ``"completed||সম্পন্ন"``).  Matching is case-insensitive and digit-normalised.
    """
    haystack = _normalise(agent_text)
    missing: list[str] = []
    for needle in required:
        alternatives = [a for a in needle.split("||") if a.strip()]
        if not any(_normalise(alt) in haystack for alt in alternatives):
            missing.append(needle)
    return missing


def _called_names(episode: Episode) -> list[str]:
    return [c.name for c in episode.tool_calls]


def _script_matches(expected: str, reply: str) -> bool:
    actual = detect_script(reply)
    if expected in {"bangla", "banglish"}:
        return actual in {expected, "mixed"}
    if expected == "mixed":
        return actual in {"bangla", "banglish", "mixed"}
    return actual == expected


def failure_taxonomy(episode: Episode, score: ScoreResult) -> list[str]:
    """Label *why* an episode failed (best-effort, rule-based).

    The labels are deliberately coarse; the paper spot-checks them against
    human labels.  A passing episode gets no labels.
    """
    if episode.infra_error:
        return ["infra_error"]
    labels: list[str] = []
    agent_text = episode.agent_text()
    if agent_text and address_form_of(agent_text) == "tui":
        labels.append("address_violation")
    if (
        agent_text
        and episode.expected_script
        and not _script_matches(episode.expected_script, agent_text)
    ):
        labels.append("wrong_language")
    if episode.hit_step_limit:
        labels.append("step_limit")
    if episode.budget_aborted:
        labels.append("budget_abort")
    if episode.simulator_noncompliant:
        labels.append("simulator_noncompliant")

    if score.reward == 1:
        return sorted(set(labels))
    if score.forbidden_called:
        labels.append("policy_violation")
    if not score.db_match:
        write_calls = [c for c in episode.tool_calls if c.error is None]
        expected = {a.tool for a in episode.task.expected_actions}
        called = {c.name for c in write_calls}
        if expected and not (expected & called):
            labels.append("wrong_tool")
        elif expected & called:
            labels.append("wrong_args")
        else:
            labels.append("premature_end")
    if not score.outputs_ok:
        labels.append("missing_output")
    if not episode.transcript:
        labels.append("premature_end")
    return sorted(set(labels))


def score_episode(task: Task, episode: Episode) -> ScoreResult:
    """Score one episode against the task's ground truth."""
    db_match = db_hash(episode.final_db) == task.final_db_hash
    agent_text = episode.agent_text()
    missing = match_required_outputs(task.required_outputs, agent_text)
    outputs_ok = not missing

    forbidden = set(task.forbidden_actions)
    called = _called_names(episode)
    forbidden_called = sorted({name for name in called if name in forbidden})

    reward = int(db_match and outputs_ok and not forbidden_called)
    score = ScoreResult(
        task_id=task.id,
        reward=reward,
        db_match=db_match,
        outputs_ok=outputs_ok,
        forbidden_called=forbidden_called,
        missing_outputs=missing,
        failure_labels=[],
        detail={
            "scoring_version": SCORING_VERSION,
            "outcome_bucket": failure_bucket(reward, []),  # refined after taxonomy
            "tool_calls": called,
            "n_turns": len(episode.transcript),
            # Additive inside the existing free-form `detail` dict: the public
            # result-JSON top-level schema is unchanged. This lets the Phase 8
            # action-consistency metric compare names *and* normalised args.
            "tool_call_specs": [
                {"name": call.name, "args": call.args} for call in episode.tool_calls
            ],
        },
    )
    score.failure_labels = failure_taxonomy(episode, score)
    score.detail["outcome_bucket"] = failure_bucket(score.reward, score.failure_labels)
    if episode.infra_error_reason:
        score.detail["infra_error_reason"] = episode.infra_error_reason
    return score
