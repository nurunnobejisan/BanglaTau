from __future__ import annotations

import math

import pytest
from banglatau.metrics import (
    FidelityResult,
    address_form_match,
    aggregate,
    numeral_consistency,
    pass_hat_k,
    script_match,
)


def test_pass_hat_k_basic():
    assert pass_hat_k(3, 3, 1) == 1.0
    assert pass_hat_k(2, 4, 2) == math.comb(2, 2) / math.comb(4, 2)


def test_pass_hat_k_zero_successes():
    assert pass_hat_k(0, 4, 1) == 0.0


def test_pass_hat_k_validation():
    with pytest.raises(ValueError):
        pass_hat_k(0, 0, 1)
    with pytest.raises(ValueError):
        pass_hat_k(1, 4, 0)
    with pytest.raises(ValueError):
        pass_hat_k(1, 4, 5)


def test_script_match():
    assert script_match("bangla", "আমার ব্যালেন্স") is True
    assert script_match("banglish", "bhai amar balance") is True
    assert script_match("bangla", "hello world") is False
    # mixed reply counts for bangla/banglish
    assert script_match("bangla", "আমার balance koto") is True


def test_address_form_match():
    assert address_form_match("tumi", "তুমি কেমন") is True
    assert address_form_match("tumi", "তুই কি") is False
    # neutral reply (no marker) is ok
    assert address_form_match("tumi", "balance is 100") is True


def test_numeral_consistency():
    assert numeral_consistency("৳100 and 50") is True
    assert numeral_consistency("৳১00") is False


def test_fidelity_result_rates():
    f = FidelityResult(script_ok=2, address_ok=1, numeral_ok=3, total=4)
    assert f.script_rate == 0.5
    assert f.address_rate == 0.25
    assert f.numeral_rate == 0.75
    d = f.as_dict()
    assert d["n"] == 4


def test_fidelity_zero_total():
    f = FidelityResult()
    assert f.script_rate == 0.0


def test_aggregate_pass_at():
    from banglatau.scoring import ScoreResult

    scores = {
        "t1": [
            ScoreResult(
                task_id="t1",
                reward=1,
                db_match=True,
                outputs_ok=True,
                forbidden_called=[],
                missing_outputs=[],
                failure_labels=[],
            ),
            ScoreResult(
                task_id="t1",
                reward=1,
                db_match=True,
                outputs_ok=True,
                forbidden_called=[],
                missing_outputs=[],
                failure_labels=[],
            ),
        ],
        "t2": [
            ScoreResult(
                task_id="t2",
                reward=0,
                db_match=False,
                outputs_ok=True,
                forbidden_called=[],
                missing_outputs=[],
                failure_labels=[],
            )
        ],
    }
    agg = aggregate("banglish-user", "mfs", scores)
    assert agg.n_tasks == 2
    d = agg.as_dict()
    assert "pass^1" in d["pass_hat"]
    assert d["mean_reward"] >= 0


def test_aggregate_with_replies():
    from banglatau.scoring import ScoreResult

    scores = {
        "t1": [
            ScoreResult(
                task_id="t1",
                reward=1,
                db_match=True,
                outputs_ok=True,
                forbidden_called=[],
                missing_outputs=[],
                failure_labels=[],
            )
        ]
    }
    replies = [("bangla", "tumi", "আপনার ব্যালেন্স ১০০")]
    agg = aggregate("bn-user", "mfs", scores, replies)
    assert agg.fidelity.total == 1
