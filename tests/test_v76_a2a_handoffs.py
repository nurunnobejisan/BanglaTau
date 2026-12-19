"""v76-82: A2A multi-agent handoffs with shared DB-state consistency."""

from __future__ import annotations

import pytest
from banglatau.a2a import (
    HandoffError,
    SharedDBHandoffCoordinator,
    run_triage_kyc_dispute,
)
from banglatau.domains import load_domain


def _mfs_case() -> tuple[dict, dict, dict, dict]:
    dom = load_domain("mfs")
    db = dom.fresh_db()
    txn = next(t for t in db["transactions"] if t["status"] == "completed" and t.get("from") == "01000000101")
    acc = next(a for a in db["accounts"] if a["phone"] == "01000000101")
    return dom, db, acc, txn


def test_triage_kyc_dispute_handoff_shared_db_consistency() -> None:
    dom, db, acc, txn = _mfs_case()
    db_id = id(db)
    disputes_before = len(db.get("disputes", []))

    res = run_triage_kyc_dispute(
        db=db,
        tools=dom.tools,
        phone=acc["phone"],
        txn_id=txn["txn_id"],
        nid_last4=acc["nid_last4"],
        dob=acc["dob"],
        reason="wrong_recipient",
    )

    assert res["ok"] is True
    assert res["active_agent"] == "dispute_resolution"
    assert res["shared_db_object_identity"] == db_id
    assert res["dispute_in_shared_db"] is True
    assert len(db["disputes"]) == disputes_before + 1
    # same object, not a copy
    dispute_key = res["dispute"].get("ticket") or (res["dispute"].get("dispute") or {}).get("ticket")
    assert dispute_key
    assert db["disputes"][-1].get("ticket") == dispute_key or db["disputes"][-1].get("dispute_id") == dispute_key

    trail = [(h["from_agent"], h["to_agent"]) for h in res["handoffs"]]
    assert trail == [
        ("frontline_triage", "kyc_verification"),
        ("kyc_verification", "dispute_resolution"),
    ]
    agents = [e["agent"] for e in res["tool_log"]]
    assert agents == ["frontline_triage", "frontline_triage", "kyc_verification", "dispute_resolution"]


def test_handoff_requires_kyc_facts() -> None:
    _, db, acc, txn = _mfs_case()
    coord = SharedDBHandoffCoordinator(db=db)
    coord.handoff(
        "kyc_verification",
        summary=f"Customer {acc['phone']} reported issue on {txn['txn_id']}",
        verified_facts={"phone": acc["phone"], "txn_id": txn["txn_id"]},
    )
    with pytest.raises(HandoffError, match="dropped required KYC facts"):
        coord.handoff(
            "dispute_resolution",
            summary="identity checked",
            verified_facts={"phone": acc["phone"]},
            required_kyc_keys=("phone", "txn_id", "kyc_verified"),
        )
    assert coord.active_agent == "kyc_verification"


def test_handoff_blocks_raw_sensitive_data() -> None:
    _, db, _, _ = _mfs_case()
    coord = SharedDBHandoffCoordinator(db=db)
    with pytest.raises(HandoffError, match="raw sensitive data"):
        coord.handoff("kyc_verification", summary="pin=1234 for 01000000101", verified_facts={"phone": "01000000101"})
    with pytest.raises(HandoffError, match="raw sensitive data"):
        coord.handoff("kyc_verification", summary="nid=1234567890123", verified_facts={"phone": "01000000101"})


def test_wrong_kyc_blocks_dispute_resolution() -> None:
    dom, db, acc, txn = _mfs_case()
    with pytest.raises(HandoffError, match="KYC verification failed"):
        run_triage_kyc_dispute(
            db=db,
            tools=dom.tools,
            phone=acc["phone"],
            txn_id=txn["txn_id"],
            nid_last4="0000",
            dob=acc["dob"],
            reason="wrong_recipient",
        )
    # no dispute was created on the shared DB
    assert not any(d.get("txn_id") == txn["txn_id"] for d in db.get("disputes", []))


def test_coordinator_uses_same_db_object() -> None:
    dom, db, acc, _txn = _mfs_case()
    coord = SharedDBHandoffCoordinator(db=db)
    # mutation through tool call must be visible on original db
    coord.call_tool(dom.tools["get_account"], phone=acc["phone"])
    coord.assert_shared_db(db)
    other = dom.fresh_db()
    with pytest.raises(HandoffError, match="DB-state consistency violation"):
        coord.assert_shared_db(other)
