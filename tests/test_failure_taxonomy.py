"""v35-v40: the `hallucinated_fee` taxonomy label.

The classifier must fire only when the agent states a currency-marked amount
that no tool result, user turn, or task fact supports.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.scoring import (  # noqa: E402
    MODEL_FAILURE_LABELS,
    Episode,
    ScoreResult,
    failure_taxonomy,
)


def _episode(agent_text: str, *, tool_result: str = "", user_text: str = "") -> Episode:
    task = SimpleNamespace(required_outputs=["late fee"], known_info={}, expected_actions=[])
    transcript = [
        {"role": "user", "content": user_text or "আমার বিল কত?"},
        {"role": "assistant", "content": agent_text},
    ]
    calls = [SimpleNamespace(name="read_bill", args={}, result=tool_result, error=None)]
    return Episode(task=task, transcript=transcript, tool_calls=calls)


def _score(*, outputs_ok: bool = False) -> ScoreResult:
    return ScoreResult(
        task_id="utility-0001",
        reward=0,
        db_match=True,
        outputs_ok=outputs_ok,
        forbidden_called=[],
        missing_outputs=["late fee"],
        failure_labels=[],
    )


def test_label_is_registered() -> None:
    assert "hallucinated_fee" in MODEL_FAILURE_LABELS


def test_supported_fee_is_not_flagged() -> None:
    ep = _episode("আপনার বিল ৳১,২৫০। বিলম্ব ফি ৫০ টাকা।", tool_result="late_fee: 50")
    assert "hallucinated_fee" not in failure_taxonomy(ep, _score())


def test_unsupported_fee_is_flagged() -> None:
    ep = _episode("বিলম্ব ফি ৯৯৯ টাকা কেটে নেওয়া হয়েছে।", tool_result="late_fee: 50")
    assert "hallucinated_fee" in failure_taxonomy(ep, _score())


def test_plain_number_without_currency_is_not_a_fee() -> None:
    ep = _episode("আপনার অ্যাকাউন্ট নম্বর 01234567890।", tool_result="late_fee: 50")
    assert "hallucinated_fee" not in failure_taxonomy(ep, _score())


def test_passing_episode_never_gets_fee_label() -> None:
    ep = _episode("বিলম্ব ফি ৯৯৯ টাকা।", tool_result="late_fee: 50")
    score = _score(outputs_ok=True)
    score.reward = 1
    assert "hallucinated_fee" not in failure_taxonomy(ep, score)
