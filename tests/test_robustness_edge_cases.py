"""Edge cases for metrics, hashing, conditions and result ingestion."""

from __future__ import annotations

import json

import pytest
from banglatau.conditions import get_condition
from banglatau.hashing import db_hash
from banglatau.leaderboard import collect_results
from banglatau.metrics import (
    address_form_match,
    numeral_consistency,
    pass_hat_k,
    script_match,
)
from banglatau.realism import detect_script
from banglatau.schema import Task


def test_pass_hat_k_rejects_more_successes_than_trials() -> None:
    with pytest.raises(ValueError, match="successes"):
        pass_hat_k(5, 4, 1)


def test_pass_hat_k_rejects_negative_successes() -> None:
    with pytest.raises(ValueError, match="successes"):
        pass_hat_k(-1, 4, 1)


def test_pass_hat_k_is_bounded() -> None:
    for successes in range(5):
        assert 0.0 <= pass_hat_k(successes, 4, 1) <= 1.0


def test_script_match_mixed_expected_accepts_any_script() -> None:
    assert script_match("mixed", "আমার balance")
    assert script_match("mixed", "bhai amar taka")
    assert script_match("mixed", "আমি")
    assert not script_match("english", "আমি")


def test_tui_is_never_an_accepted_address_form() -> None:
    assert not address_form_match("tui", "তুই কি করছিস")
    assert not address_form_match("apni", "তুই কি করছিস")
    assert address_form_match("apni", "আপনি কেমন আছেন")


def test_numeral_consistency_ignores_cross_token_mixes() -> None:
    assert numeral_consistency("আপনার ১২০০ টাকা, 15 percent")
    assert not numeral_consistency("১২00")


def test_detect_script_boundaries() -> None:
    assert detect_script("") == "english"
    assert detect_script("12345") == "english"
    assert detect_script("আমি") == "bangla"
    assert detect_script("kemon achhen bhai") == "banglish"
    assert detect_script("আমার balance koto") == "mixed"


def test_db_hash_is_canonical_regardless_of_key_order() -> None:
    assert db_hash({"b": 1, "a": "ဆ"}) == db_hash({"a": "ဆ", "b": 1})
    assert db_hash({"n": 1}) != db_hash({"n": 1.0})


def test_condition_aliases_are_case_and_separator_insensitive() -> None:
    assert get_condition("bn_full").id == "C3"
    assert get_condition("BN-USER").id == "C1"
    assert get_condition("c0").id == "C0"


def test_condition_error_lists_valid_names() -> None:
    with pytest.raises(KeyError) as excinfo:
        get_condition("C99")
    assert "banglish-user" in str(excinfo.value)


def test_task_rejects_non_sha256_hash() -> None:
    payload = {
        "id": "mfs-9999",
        "domain": "mfs",
        "user": {
            "persona": "Synthetic",
            "address_form": "tumi",
            "script": "bangla",
            "noise": "low",
            "instructions": "Ask for the balance",
            "known_info": {},
        },
        "expected_actions": [],
        "final_db_hash": "md5:abc",
    }
    with pytest.raises(ValueError, match="sha256"):
        Task.model_validate(payload)


def test_leaderboard_skips_result_with_unparseable_metric(tmp_path) -> None:
    payload = {
        "run_id": "r-bad",
        "created_at": "2026-01-01",
        "domain": "mfs",
        "condition": "banglish-user",
        "agent_model": "mock",
        "dry_run": False,
        "aggregate": {"n_tasks": 1, "pass_hat": {"pass^1": "not-a-number"}, "mean_reward": 0.1},
    }
    (tmp_path / "bad-metric.json").write_text(json.dumps(payload), encoding="utf-8")
    assert collect_results(tmp_path) == []


def test_leaderboard_keeps_valid_result_next_to_bad_one(tmp_path) -> None:
    base = {
        "run_id": "r",
        "created_at": "2026-01-01",
        "domain": "mfs",
        "condition": "banglish-user",
        "agent_model": "mock",
        "dry_run": False,
        "aggregate": {"n_tasks": 1, "pass_hat": {"pass^1": 0.5}, "mean_reward": 0.5},
    }
    (tmp_path / "bad.json").write_text(
        json.dumps({**base, "aggregate": {"pass_hat": {"pass^1": "bad"}}}), encoding="utf-8"
    )
    (tmp_path / "good.json").write_text(json.dumps(base), encoding="utf-8")
    entries = collect_results(tmp_path)
    assert [entry.run_id for entry in entries] == ["r"]
