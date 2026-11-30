"""CPU-testable logic for Phase 4 rejection sampling.

The GPU entrypoint (``rejection_sample.py``) only builds LiteLLM models and
calls ``run_episode``.  Everything that decides whether a trajectory is kept,
how failures are labelled, and which episodes are in the plan lives here.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from banglatau.metrics import address_form_match, numeral_consistency, script_match
from banglatau.scoring import Episode, ScoreResult


@dataclass(frozen=True)
class PlanItem:
    domain: str
    task_id: str
    condition: str
    sample_index: int

    @property
    def key(self) -> str:
        return f"{self.task_id}:{self.condition}:{self.sample_index}"


def build_plan(
    task_ids: Iterable[tuple[str, str]],
    conditions: Iterable[str],
    samples_per_task: int,
    *,
    max_episodes: int,
) -> list[PlanItem]:
    """Deterministic episode plan, capped by a local compute budget."""
    plan: list[PlanItem] = []
    for domain, task_id in task_ids:
        for condition in conditions:
            for index in range(samples_per_task):
                if len(plan) >= max_episodes:
                    return plan
                plan.append(PlanItem(domain, task_id, condition, index))
    return plan


def agent_text(episode: Episode) -> str:
    return "\n".join(
        str(m.get("content") or "") for m in episode.transcript if m.get("role") == "assistant"
    )


def episode_compliance(condition_id: str, episode: Episode) -> float:
    """Share of non-DONE user turns that match the condition's script."""
    from banglatau.runner import _user_turn_compliant

    flags = [
        _user_turn_compliant(condition_id, str(m.get("content") or ""))
        for m in episode.transcript
        if m.get("role") == "user" and "###DONE###" not in str(m.get("content") or "")
    ]
    return sum(flags) / len(flags) if flags else 1.0


def evaluate(
    episode: Episode,
    score: ScoreResult,
    *,
    condition_id: str,
    expected_script: str,
    expected_form: str,
    min_compliance: float = 0.90,
) -> tuple[bool, list[str]]:
    """Return ``(accepted, failure_labels)`` for one episode."""
    labels: list[str] = list(score.failure_labels)
    text = agent_text(episode)
    if not script_match(expected_script, text):
        labels.append("wrong_language")
    if not address_form_match(expected_form, text):
        labels.append("address_form_mismatch")
    if not numeral_consistency(text):
        labels.append("numeral_inconsistent")
    compliance = episode_compliance(condition_id, episode)
    if compliance < min_compliance:
        labels.append("simulator_noncompliant")
    if score.reward != 1:
        labels.append(f"reward_{score.reward}")
    labels = sorted(set(labels))
    accepted = (
        score.reward == 1
        and script_match(expected_script, text)
        and address_form_match(expected_form, text)
        and numeral_consistency(text)
        and compliance >= min_compliance
    )
    return accepted, ([] if accepted else labels)


def transcript_to_messages(episode: Episode) -> list[dict[str, Any]]:
    """Convert a runner transcript into chat messages with merged tool calls."""
    calls = [
        {"name": call.name, "args": call.args} for call in episode.tool_calls if call.error is None
    ]
    messages: list[dict[str, Any]] = []
    used = 0
    turns = episode.transcript
    for index, turn in enumerate(turns):
        role = turn.get("role")
        content = turn.get("content") or ""
        if role == "assistant":
            message: dict[str, Any] = {"role": "assistant", "content": content}
            following = 0
            while (
                index + 1 + following < len(turns)
                and turns[index + 1 + following].get("role") == "tool"
            ):
                following += 1
            if following:
                message["tool_calls"] = calls[used : used + following]
                used += following
            messages.append(message)
        elif role == "tool":
            messages.append({"role": "tool", "name": turn.get("name", ""), "content": content})
        elif role == "user":
            messages.append({"role": "user", "content": content})
    return messages


def read_done_keys(path: Path) -> set[str]:
    if not path.exists():
        return set()
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("key"):
            keys.add(str(data["key"]))
    return keys


def append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
