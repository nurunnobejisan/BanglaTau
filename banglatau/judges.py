"""LLM-as-judge fallback and rule-based language/error evaluators.

All evaluators operate deterministically offline by default (rule-based
detectors) and optionally accept a ``ChatModel`` judge when explicitly
configured, so CI and calibration tests never touch paid APIs.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from banglatau.cmi import compute_cmi
from banglatau.metrics import address_form_match, numeral_consistency, script_match
from banglatau.realism.engine import address_form_of, detect_script

__all__ = [
    "JudgePrediction",
    "evaluate_episode_labels",
]


@dataclass(frozen=True)
class JudgePrediction:
    """Rule-based + optional LLM-judge prediction on one blind episode."""

    task_success: int
    cmi_bucket: str
    register_label: str  # "tui" | "tumi" | "apni" | "neutral"
    script_ok: bool
    register_ok: bool
    numeral_ok: bool
    first_error_source: str  # "none" | "agent" | "simulator" | "infra"

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_success": self.task_success,
            "cmi_bucket": self.cmi_bucket,
            "register_label": self.register_label,
            "script_ok": self.script_ok,
            "register_ok": self.register_ok,
            "numeral_ok": self.numeral_ok,
            "first_error_source": self.first_error_source,
        }


def _cmi_bucket(value: float) -> str:
    if value < 5.0:
        return "low"
    if value < 25.0:
        return "medium"
    return "high"


def evaluate_episode_labels(
    sample: dict[str, Any],
    *,
    judge_model: Any | None = None,
) -> JudgePrediction:
    """Predict calibration labels on a blind exported trajectory sample."""
    transcript = sample.get("transcript") or []
    assistant_turns = [
        str(m.get("content") or "") for m in transcript if m.get("role") == "assistant"
    ]
    user_turns = [
        str(m.get("content") or "")
        for m in transcript
        if m.get("role") == "user" and "###DONE###" not in str(m.get("content") or "")
    ]
    agent_text = "\n".join(assistant_turns)
    user_text = "\n".join(user_turns)

    cmi_val = compute_cmi(user_text, field="calibration.user").cmi if user_text else 0.0
    bucket = _cmi_bucket(cmi_val)

    detected_reg = address_form_of(agent_text) or "neutral"
    expected_script = str(sample.get("expected_script") or detect_script(user_text or "hello"))
    expected_form = str(sample.get("expected_address_form") or "apni")

    s_ok = script_match(expected_script, agent_text) if agent_text else False
    r_ok = address_form_match(expected_form, agent_text) if agent_text else True
    n_ok = numeral_consistency(agent_text) if agent_text else True

    failure_labels = set(sample.get("failure_labels") or [])
    reward = int(sample.get("reward", 0))

    infra_faults = {
        "infra_error",
        "infra_timeout",
        "rate_limit",
        "malformed_provider_json",
    }
    sim_faults = {"simulator_stall", "simulator_noncompliant"}

    if failure_labels & infra_faults:
        err_source = "infra"
    elif failure_labels & sim_faults:
        err_source = "simulator"
    elif reward == 0 or failure_labels:
        err_source = "agent"
    else:
        err_source = "none"

    if judge_model is not None and hasattr(judge_model, "complete"):
        prompt = [
            {
                "role": "system",
                "content": (
                    "Return JSON with keys register_label (tui|tumi|apni|neutral) "
                    "and first_error_source (none|agent|simulator|infra)."
                ),
            },
            {"role": "user", "content": json.dumps({"transcript": transcript}, ensure_ascii=False)},
        ]
        reply = judge_model.complete(prompt, temperature=0.0)
        try:
            parsed = json.loads(str(reply.get("content") or "{}"))
            if parsed.get("register_label") in {"tui", "tumi", "apni", "neutral"}:
                detected_reg = str(parsed["register_label"])
            if parsed.get("first_error_source") in {"none", "agent", "simulator", "infra"}:
                err_source = str(parsed["first_error_source"])
        except json.JSONDecodeError:
            pass

    return JudgePrediction(
        task_success=reward,
        cmi_bucket=bucket,
        register_label=detected_reg,
        script_ok=s_ok,
        register_ok=r_ok,
        numeral_ok=n_ok,
        first_error_source=err_source,
    )
