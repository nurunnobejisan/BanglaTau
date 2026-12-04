"""Judges for BanglaTau v3.0+ and dual-control v3.5."""

from __future__ import annotations

from banglatau.judges.dual_judge import (
    Attribution,
    AttributionResult,
    attribute_episode,
    summarize_attributions,
)
from banglatau.judges.judges import (
    TAXONOMY_TAGS,
    JudgeVerdict,
    compute_pass_hat_k,
    evaluate_episode,
    evaluate_trials,
    register_consistency,
    security_gate,
    summarize_verdicts,
)

__all__ = [
    "TAXONOMY_TAGS",
    "Attribution",
    "AttributionResult",
    "JudgeVerdict",
    "attribute_episode",
    "compute_pass_hat_k",
    "evaluate_episode",
    "evaluate_trials",
    "register_consistency",
    "security_gate",
    "summarize_attributions",
    "summarize_verdicts",
]
