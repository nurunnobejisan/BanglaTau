"""Phase 6d unit tests: standalone GRPO reward."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
if str(SCRIPTS_TRAIN) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_TRAIN))

import reward as rw  # noqa: E402
from banglatau.hashing import db_hash as core_db_hash  # noqa: E402


def _input(**overrides: object) -> rw.RewardInput:
    db = {"accounts": [{"phone": "01000000901", "balance": 800}]}
    values: dict[str, object] = {
        "final_db": db,
        "expected_db_hash": rw.db_hash(db),
        "required_outputs": ["800"],
        "forbidden_actions": ["send_money"],
        "expected_tool_names": ["verify_identity", "get_balance"],
        "actual_tool_names": ["verify_identity", "get_balance"],
        "agent_text": "আপনার ব্যালেন্স ৮০০ টাকা।",
        "conversation_text": "NID 9001 DOB 1982-01-02 verify_identity get_balance",
        "expected_script": "bangla",
        "tool_result_numbers": ["800"],
        "kyc_values": ["9001", "1982-01-02"],
        "write_tool_names": ["send_money", "cash_out"],
    }
    values.update(overrides)
    return rw.RewardInput(**values)  # type: ignore[arg-type]


def test_db_hash_matches_core() -> None:
    db = {"b": 2, "a": [1, None, True]}
    assert rw.db_hash(db) == core_db_hash(db)


def test_gold_episode_gets_full_positive_reward() -> None:
    result = rw.compute_reward(_input())
    assert result["task_success"] == 1.0
    assert result["correct_tool_sequence_prefix"] == 1.0
    assert result["kyc_in_policy_order"] == 1.0
    assert result["used_tui_to_customer"] == 0.0
    assert result["script_mismatch"] == 0.0
    assert result["wrong_fee_or_number"] == 0.0
    assert result["forbidden_action"] == 0.0
    assert result["total"] == 1.2


def test_each_penalty_fires_independently() -> None:
    base = rw.compute_reward(_input())
    assert rw.compute_reward(_input(agent_text="তুই ৮০০"))["used_tui_to_customer"] == 1.0
    assert rw.compute_reward(_input(agent_text="Your balance is 800."))["script_mismatch"] == 1.0
    assert rw.compute_reward(_input(agent_text="ব্যালেন্স ৯৯৯ টাকা।"))[
        "wrong_fee_or_number"
    ] == 1.0
    assert rw.compute_reward(_input(actual_tool_names=["send_money"]))["forbidden_action"] == 1.0
    assert rw.compute_reward(_input(actual_tool_names=["get_balance"]))[
        "correct_tool_sequence_prefix"
    ] == 0.0
    assert base["total"] > 0


def test_weights_are_configurable() -> None:
    weights = rw.RewardWeights.from_dict({"task_success": 2.0, "used_tui_to_customer": -1.0,
                                          "unknown_weight": 99})
    result = rw.compute_reward(_input(), weights)
    assert result["total"] == 2.0 + 0.1 + 0.1
    assert rw.compute_reward(_input(agent_text="তুই ৮০০"), weights)["total"] == pytest.approx(1.2)


def test_normalize_handles_bangla_digits() -> None:
    assert rw.normalize("১২৩  Tk ") == "123 tk"
