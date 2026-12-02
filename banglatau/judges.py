"""Language-fidelity judges for BanglaTau evaluation.

These judges evaluate whether an agent's response respects the language
requirements of the current condition (C0-C5): script usage, address form
mirroring, and numeral/currency consistency.

Following the project's existing patterns in ``metrics.py`` and ``scoring.py``,
these judges are deterministic, unit-testable, and condition-aware.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from banglatau.metrics import FidelityResult as MetricsFidelityResult
from banglatau.metrics import (
    Aggregate as MetricsAggregate,
    script_match as metrics_script_match,
    address_form_match as metrics_address_form_match,
    numeral_consistency as metrics_numeral_consistency,
)
from banglatau.realism.engine import address_form_of, detect_script
from banglatau.scoring import ScoreResult

__all__ = [
    "FidelityResult",
    "LanguageFidelityJudge",
    "judge",
    "aggregate",
    "aggregate_many",
]


# ---------------------------------------------------------------------------
# FidelityResult – a self-contained result container (mirrors
# banglatau.metrics.FidelityResult but is deliberately independent so it can
# be used outside the full metrics pipeline).
# ---------------------------------------------------------------------------


@dataclass
class FidelityResult:
    """Results of a single language-fidelity check."""

    script_ok: bool = False
    address_ok: bool = True  # neutral default (see `address_form_of` docs)
    numeral_ok: bool = True  # neutral default
    total: int = 0

    @property
    def script_rate(self) -> float:
        return float(self.script_ok) / self.total if self.total else 0.0

    @property
    def address_rate(self) -> float:
        return float(self.address_ok) / self.total if self.total else 0.0

    @property
    def numeral_rate(self) -> float:
        return float(self.numeral_ok) / self.total if self.total else 0.0

    def add(self, script_ok: bool, address_ok: bool, numeral_ok: bool) -> None:
        """Accumulate one check's results."""
        self.total += 1
        self.script_ok += int(script_ok)
        self.address_ok += int(address_ok)
        self.numeral_ok += int(numeral_ok)

    def merge(self, other: "FidelityResult") -> "FidelityResult":
        """Merge another FidelityResult into this one."""
        return FidelityResult(
            script_ok=self.script_ok + other.script_ok,
            address_ok=self.address_ok + other.address_ok,
            numeral_ok=self.numeral_ok + other.numeral_ok,
            total=self.total + other.total,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "n": self.total,
            "script_match": round(self.script_rate, 4),
            "address_form_match": round(self.address_rate, 4),
            "numeral_consistency": round(self.numeral_rate, 4),
        }


# ---------------------------------------------------------------------------
# LanguageFidelityJudge – condition-aware judge class.
# ---------------------------------------------------------------------------


class LanguageFidelityJudge:
    """Evaluate language fidelity for a single agent reply given a condition.

    The judge is *condition-aware*: it knows which scripts, address forms, and
    numeral conventions are expected for the given ``Condition`` (C0–C5).

    Usage::

        judge = LanguageFidelityJudge(condition=get_condition("C2"))
        result = judge.evaluate(script="banglish", address_form="tumi",
                                reply_text="bhalo achi")
        # result is a FidelityResult
    """

    def __init__(self, condition: object | None = None) -> None:
        """``condition`` may be a ``Condition`` instance, a condition id string,
        or ``None`` (defaults to C0 / English-only behaviour)."""
        if condition is None:
            from banglatau.conditions import get_condition
            condition = get_condition("C0")
        if isinstance(condition, str):
            from banglatau.conditions import get_condition
            condition = get_condition(condition)
        self.condition = condition

    # -- script matching ------------------------------------------------------

    def check_script(self, reply_text: str) -> bool:
        """Does ``reply_text`` use the script expected for the condition?"""
        expected_script = self._expected_script()
        return metrics_script_match(expected_script, reply_text)

    def _expected_script(self) -> str:
        """Return the expected script for the current condition."""
        # C0-C2: English user → English expected; C1-C5: Bangla user → Bangla
        if self.condition.id in {"C0", "C2"}:
            return "english"
        # C1, C3-C5: Bangla user
        return "bangla"

    # -- address form mirroring -----------------------------------------------

    def check_address_form(self, reply_text: str, expected_form: str) -> bool:
        """Does ``reply_text`` mirror the expected address form?"""
        actual = address_form_of(reply_text)
        if actual is None:
            # neutral reply (no address form detected) → match expected only
            # if the expected form is also neutral/unspecified
            return expected_form in {"tui", "tumi"}  # both are acceptable neutrally
        return metrics_address_form_match(expected_form, actual)

    # -- numeral consistency --------------------------------------------------

    def check_numeral_consistency(self, reply_text: str) -> bool:
        """Are Bangla and ASCII digits kept separate in ``reply_text``?"""
        return metrics_numeral_consistency(reply_text)

    # -- full evaluation ------------------------------------------------------

    def evaluate(
        self,
        *,
        script: str | None = None,
        address_form: str | None = None,
        reply_text: str,
    ) -> FidelityResult:
        """Evaluate language fidelity for one reply.

        Keyword arguments are optional; if ``reply_text`` is provided all three
        checks are run.  Individual checks can be skipped by passing ``None``
        for their ``reply_text``/``address_form``.
        """
        result = FidelityResult(total=1)

        if reply_text is not None:
            result.script_ok = self.check_script(reply_text)

            if address_form is not None:
                # Determine the expected address form from the condition
                expected_form = self._expected_address_form()
                result.address_ok = self.check_address_form(reply_text, expected_form)
            else:
                # Neutral when no expected form is specified
                result.address_ok = True

            result.numeral_ok = self.check_numeral_consistency(reply_text)
        else:
            # No reply text → neutral results
            result.script_ok = True
            result.address_ok = True
            result.numeral_ok = True

        return result

    def _expected_address_form(self) -> str:
        """Return the expected address form for the current condition.

        C0, C2: tui (never তুই towards a customer)
        C1, C3-C5: tumi (standard polite form)
        """
        if self.condition.id in {"C0", "C2"}:
            return "tui"
        return "tumi"


# ---------------------------------------------------------------------------
# Convenience judge (single-evaluate).
# ---------------------------------------------------------------------------


def judge(
    condition: str | object,
    *,
    script: str | None = None,
    address_form: str | None = None,
    reply_text: str,
) -> FidelityResult:
    """Quick language-fidelity check for one reply.

    Example::
        result = judge("C2", reply_text="bhalo achi")
        print(result.script_rate)  # 1.0 or 0.0
    """
    from banglatau.conditions import get_condition

    if isinstance(condition, str):
        cond = get_condition(condition)
    elif isinstance(condition, object) and hasattr(condition, "id"):
        cond = condition
    else:
        cond = get_condition("C0")

    return LanguageFidelityJudge(cond).evaluate(
        script=script, address_form=address_form, reply_text=reply_text
    )


# ---------------------------------------------------------------------------
# Aggregate (multi-task, multi-trial) – mirrors banglatau.metrics.aggregate.
# ---------------------------------------------------------------------------


def aggregate(
    condition: str | object,
    domain: str,
    scores_by_task: dict[str, list[ScoreResult]],
    replies: Sequence[tuple[str, str, str]] = (),  # (expected_script, expected_form, reply)
) -> MetricsAggregate:
    """Aggregate per-task scores plus language-fidelity labels.

    This mirrors ``banglatau.metrics.aggregate`` but uses the ``judge``
    infrastructure for fidelity computation.
    """
    from banglatau.conditions import get_condition

    if isinstance(condition, str):
        cond = get_condition(condition)
    elif isinstance(condition, object) and hasattr(condition, "id"):
        cond = condition
    else:
        cond = get_condition("C0")

    agg = MetricsAggregate(condition=cond.id, domain=domain, n_tasks=len(scores_by_task))
    for task_id, results in scores_by_task.items():
        agg.rewards[task_id] = [r.reward for r in results]
        agg.failures.update(r.failure_labels for r in results)
    for expected_script, expected_form, reply in replies:
        agg.fidelity.total += 1
        agg.fidelity.script_ok += int(metrics_script_match(expected_script, reply))
        agg.fidelity.address_ok += int(metrics_address_form_match(expected_form, address_form_of(reply)))
        agg.fidelity.numeral_ok += int(metrics_numeral_consistency(reply))
    return agg


def aggregate_many(aggregates: Sequence[MetricsAggregate]) -> list[dict[str, Any]]:
    return [a.as_dict() for a in aggregates]