"""Tests for v3.0 Phase 3: logistics, utility, and cross_domain packs."""

from __future__ import annotations

from pathlib import Path

import pytest
from banglatau.agent import MockAgent
from banglatau.cli import main
from banglatau.conditions import get_condition
from banglatau.domain_api import ToolError
from banglatau.domains import load_domain
from banglatau.oracle import replay, run_oracle
from banglatau.runner import run_episode
from banglatau.scoring import score_episode
from banglatau.simulator import MockUserSimulator
from banglatau.tasksets import find_duplicates

V3_DOMAINS = Path(__file__).resolve().parent.parent / "eval" / "v3.0" / "domains"


@pytest.mark.parametrize(
    ("domain_name", "expected_count"),
    [
        ("logistics", 40),
        ("utility", 40),
        ("cross_domain", 20),
    ],
)
def test_v3_new_domains_oracle_and_uniqueness(domain_name: str, expected_count: int) -> None:
    dom = load_domain(domain_name, root=V3_DOMAINS)
    assert len(dom.tasks) == expected_count
    assert not find_duplicates({domain_name: dom.tasks})

    results = run_oracle(domain_name, root=V3_DOMAINS)
    assert len(results) == expected_count
    for res in results:
        assert res.ok, f"{res.task_id} failed: {res.error}"

    # Verify fallback load_domain(domain_name) without explicit root works too
    dom_fallback = load_domain(domain_name)
    assert replay(dom_fallback.tasks[0], dom_fallback).ok is True


def test_logistics_and_utility_mock_episodes() -> None:
    for domain_name in ("logistics", "utility", "cross_domain"):
        dom = load_domain(domain_name, root=V3_DOMAINS)
        ep = run_episode(
            dom.tasks[0],
            dom,
            MockAgent(mode="perfect", language="banglish"),
            MockUserSimulator(),
            get_condition("C2"),
        )
        score = score_episode(dom.tasks[0], ep)
        assert score.db_match is True
        assert score.reward == 1


def test_utility_hardware_seal_and_surcharge_policy_guards() -> None:
    util = load_domain("utility", root=V3_DOMAINS)
    db = util.fresh_db()

    # Overdue UB-6001 base=1200 -> 5% surcharge = 1260 required
    pay = util.tools["pay_postpaid_bill"]
    with pytest.raises(ToolError, match="1260"):
        pay.fn(
            db,
            pay.args_model.model_validate(
                {
                    "phone": "01000000402",
                    "nid_last4": "6209",
                    "dob": "1993-08-21",
                    "bill_id": "UB-6001",
                    "amount_bdt": 1200,
                    "payment_method": "shaplapay",
                }
            ),
        )

    # Hardware-seal broken MTR-5006 must refuse remote tamper clear
    clear = util.tools["clear_meter_tamper_lock"]
    with pytest.raises(ToolError, match="hardware seal"):
        clear.fn(
            db,
            clear.args_model.model_validate(
                {
                    "phone": "01000000403",
                    "nid_last4": "7845",
                    "dob": "1977-01-17",
                    "meter_id": "MTR-5006",
                }
            ),
        )


def test_cross_domain_composite_updates_multiple_sandboxes() -> None:
    cross = load_domain("cross_domain", root=V3_DOMAINS)
    db = cross.fresh_db()

    cancel = cross.tools["fc_cancel_order"]
    cancel.fn(
        db,
        cancel.args_model.model_validate(
            {"order_id": "O1004", "customer_id": "C004", "phone_last4": "0104"}
        ),
    )
    settle = cross.tools["cross_settle_order_refund_to_mfs"]
    out = settle.fn(
        db,
        settle.args_model.model_validate(
            {
                "order_id": "O1004",
                "customer_id": "C004",
                "phone_last4": "0104",
                "mfs_phone": "01000000104",
                "nid_last4": "6650",
                "dob": "1999-07-19",
            }
        ),
    )
    assert out["ok"] is True
    assert out["new_mfs_balance"] == 1540
    # Double settlement rejected
    with pytest.raises(ToolError, match="already settled"):
        settle.fn(
            db,
            settle.args_model.model_validate(
                {
                    "order_id": "O1004",
                    "customer_id": "C004",
                    "phone_last4": "0104",
                    "mfs_phone": "01000000104",
                    "nid_last4": "6650",
                    "dob": "1999-07-19",
                }
            ),
        )


def test_cli_run_v3_domain_dry_run(tmp_path: Path) -> None:
    out = tmp_path / "logistics.json"
    rc = main(
        ["run", "--domain", "logistics", "--condition", "C2", "--limit", "2", "--dry-run", "--out", str(out)]
    )
    assert rc == 0
    assert out.exists()
