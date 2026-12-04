"""Tests for MultiDomainEnvironment and cross-domain oracle/runner integration."""

from __future__ import annotations

import pytest
from banglatau.conditions import get_condition
from banglatau.domain_api import ToolError
from banglatau.domains import load_domain
from banglatau.domains.orchestrator import MultiDomainEnvironment
from banglatau.runner import make_agent, make_simulator, run_episode
from banglatau.schema import load_tasks
from banglatau.scoring import score_episode


def test_orchestrator_mounts_and_links_customers() -> None:
    env = MultiDomainEnvironment()
    assert set(env.mounted_names) == {"mfs", "fcommerce", "bank", "telecom"}
    assert "mfs.get_balance" in env.tools
    assert "bank.transfer" in env.tools
    assert "fcommerce.cancel_order" in env.tools
    assert "telecom.block_sim" in env.tools
    assert "cross_domain.resolve_customer_link" in env.tools

    link_by_phone = env.resolve_customer(phone_number="01000000101")
    assert link_by_phone.customer_nid == "NID-19910412-4821"
    assert link_by_phone.bank_customer_id == "CU001"
    assert link_by_phone.fcommerce_customer_id == "C001"
    assert link_by_phone.telecom_msisdn == "01910000101"

    link_by_nid = env.resolve_customer(customer_nid="NID-19910412-4821")
    assert link_by_nid == link_by_phone

    link_by_tx = env.resolve_customer(tx_reference="O1001")
    assert link_by_tx.customer_nid == "NID-19910412-4821"


def test_orchestrator_snapshot_and_restore() -> None:
    env = MultiDomainEnvironment()
    h0 = env.state_hash()
    snap = env.snapshot()

    env.execute_tool(
        "bank.transfer",
        {
            "customer_id": "CU001",
            "nid_last4": "4821",
            "dob": "1991-04-12",
            "from_account": "A1001001",
            "to_account": "A1001002",
            "amount": 5000,
        },
    )
    assert env.state_hash() != h0

    restored_hash = env.restore(snap)
    assert restored_hash == h0
    assert env.state_hash() == h0


def test_orchestrator_execute_atomic_rollback_on_failure() -> None:
    env = MultiDomainEnvironment()
    h0 = env.state_hash()

    res = env.execute_atomic(
        [
            (
                "bank.transfer",
                {
                    "customer_id": "CU001",
                    "nid_last4": "4821",
                    "dob": "1991-04-12",
                    "from_account": "A1001001",
                    "to_account": "A1001002",
                    "amount": 1000,
                },
            ),
            (
                "mfs.send_money",
                {
                    "from_phone": "01000000105",  # unverified KYC -> fails!
                    "to_phone": "01000000101",
                    "amount": 500,
                    "nid_last4": "3345",
                    "dob": "1978-01-30",
                },
            ),
        ]
    )
    assert res["ok"] is False
    assert res["rolled_back"] is True
    assert res["failed_step"] == 1
    assert res["restored_hash"] == h0
    assert env.state_hash() == h0


def test_orchestrator_unknown_snapshot_raises() -> None:
    env = MultiDomainEnvironment()
    with pytest.raises(KeyError):
        env.restore("missing-snap")


def test_orchestrator_unknown_tool_raises() -> None:
    env = MultiDomainEnvironment()
    with pytest.raises(ToolError):
        env.execute_tool("nope.tool", {})


def test_cross_domain_mock_episode_passes() -> None:
    dom = load_domain("cross_domain")
    tasks = load_tasks("cross_domain")
    assert len(tasks) == 80

    cond = get_condition("C2")
    agent = make_agent("mock/perfect", dom, cond)
    sim = make_simulator("mock/user")
    for task in tasks[:4]:
        ep = run_episode(task, dom, agent, sim, cond)
        score = score_episode(task, ep)
        assert score.reward == 1, f"{task.id} failed: {score.as_dict()}"
