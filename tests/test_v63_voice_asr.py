"""v63-69 voice/ASR-to-agent helpers."""

from __future__ import annotations

from banglatau.voice import normalize_codeswitched_transcript, turn_taking_metrics


def test_normalize_codeswitched_transcript() -> None:
    text = "Please amar balance check korun"
    out = normalize_codeswitched_transcript(text)
    assert "প্লিজ" in out
    assert "ব্যালেন্স" in out


def test_turn_taking_metrics() -> None:
    turns = [
        {"role": "user", "start_ms": 0, "end_ms": 900},
        {"role": "assistant", "start_ms": 1200, "end_ms": 1800},
        {"role": "user", "start_ms": 2000, "end_ms": 2600},
    ]
    m = turn_taking_metrics(turns)
    assert m["turn_count"] == 3
    assert m["time_to_first_agent_ms"] == 1200
    assert m["avg_turn_gap_ms"] == 250.0
    assert m["total_duration_ms"] == 2600
