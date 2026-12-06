"""Deterministic rule-based judge and optional LLM-judge fallback for calibration.

``RuleJudge`` evaluates an episode transcript offline using BanglaTau's
script, address-form, and failure-attribution detectors so calibration reports
can compare automated labels directly against human gold annotations without
requiring paid API calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from banglatau.realism.engine import address_form_of, detect_script
from banglatau.scoring import QUARANTINE_REASONS

__all__ = ["JudgePrediction", "RuleJudge"]


@dataclass(frozen=True)
class JudgePrediction:
    task_success: int
    script_ok: int
    address_form: str
    first_error_source: str  # "none" | "agent" | "simulator" | "infra"


class RuleJudge:
    """Offline rule-based judge used as the primary calibration baseline."""

    def predict(self, record: dict[str, Any]) -> JudgePrediction:
        failure_labels = list(record.get("rule_failure_labels") or [])
        quarantine_reason = record.get("quarantine_reason")
        if (
            quarantine_reason in QUARANTINE_REASONS
            or "infra_error" in failure_labels
            or "budget_abort" in failure_labels
        ):
            first_err = "infra"
        elif "simulator_noncompliant" in failure_labels:
            first_err = "simulator"
        elif int(record.get("reward", 0)) == 1 and not failure_labels:
            first_err = "none"
        elif failure_labels:
            first_err = "agent"
        else:
            first_err = "none"

        agent_reply = str(record.get("agent_text") or "")
        expected_script = str(record.get("expected_script") or "")
        actual_script = detect_script(agent_reply) if agent_reply else "english"
        if expected_script in {"bangla", "banglish"}:
            script_ok = int(actual_script in {expected_script, "mixed"})
        elif expected_script == "mixed":
            script_ok = int(actual_script in {"bangla", "banglish", "mixed"})
        else:
            script_ok = int(actual_script == expected_script) if expected_script else 1

        detected_form = address_form_of(agent_reply) if agent_reply else None
        return JudgePrediction(
            task_success=int(record.get("reward", 0)),
            script_ok=script_ok,
            address_form=detected_form or "neutral",
            first_error_source=first_err,
        )
