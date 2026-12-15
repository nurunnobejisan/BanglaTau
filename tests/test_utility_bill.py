"""v26 utility_bill domain: DESCO/WASA billing, meter reading, late-fee waivers."""

from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle


def test_utility_bill_loads_and_has_60_tasks() -> None:
    dom = load_domain("utility_bill")
    assert dom.name == "utility_bill"
    assert len(dom.tasks) >= 60
    # required tools
    for name in [
        "get_billing_account",
        "list_bills",
        "get_bill",
        "list_meter_readings",
        "record_meter_reading",
        "apply_late_fee_waiver",
    ]:
        assert name in dom.tools


def test_utility_bill_oracle_all_pass() -> None:
    res = run_oracle("utility_bill")
    failed = [r for r in res if not r.ok]
    assert not failed, f"{len(failed)} oracle failures: {[f.task_id for f in failed[:5]]}"


def test_utility_bill_disjoint_1xx_phones() -> None:
    dom = load_domain("utility_bill")
    phones = [a["phone"] for a in dom.db["billing_accounts"]]
    assert phones
    # disjoint synthetic 1xx-style phones (010000005xx range)
    assert all(p.startswith("010000005") for p in phones)
    # no overlap with core utility domain phones
    util = load_domain("utility")
    util_phones = {m["phone"] for m in util.db["meters"]}
    assert util_phones.isdisjoint(set(phones))


def test_record_meter_reading_requires_kyc_and_creates_bill() -> None:
    dom = load_domain("utility_bill")
    db = dom.fresh_db()
    record = dom.tools["record_meter_reading"].fn
    # wrong KYC
    with pytest.raises(ToolError):
        record(db, dom.tools["record_meter_reading"].args_model.model_validate({
            "account_no": "UB-3001", "nid_last4": "0000", "dob": "1980-01-15",
            "month": "2027-01", "reading_kwh": 100,
        }))
    # correct KYC creates bill
    out = record(db, dom.tools["record_meter_reading"].args_model.model_validate({
        "account_no": "UB-3001", "nid_last4": "5101", "dob": "1980-01-15",
        "month": "2027-01", "reading_kwh": 100,
    }))
    assert out["ok"] is True
    assert out["account_no"] == "UB-3001"
    assert out["month"] == "2027-01"
    assert out["amount_bdt"] == 592  # 75*5 + 25*7 + 42 = 375+175+42
    # duplicate month blocked
    with pytest.raises(ToolError):
        record(db, dom.tools["record_meter_reading"].args_model.model_validate({
            "account_no": "UB-3001", "nid_last4": "5101", "dob": "1980-01-15",
            "month": "2027-01", "reading_kwh": 100,
        }))


def test_apply_late_fee_waiver_rules() -> None:
    dom = load_domain("utility_bill")
    db = dom.fresh_db()
    waive = dom.tools["apply_late_fee_waiver"].fn
    model = dom.tools["apply_late_fee_waiver"].args_model
    # waive overdue bill
    out = waive(db, model.model_validate({
        "account_no": "UB-3001", "nid_last4": "5101", "dob": "1980-01-15",
        "bill_id": "BILL-6002", "reason": "test waiver",
    }))
    assert out["ok"] is True
    assert out["waived_bdt"] == 50
    assert out["new_total_bdt"] == 735
    # cannot waive again
    with pytest.raises(ToolError):
        waive(db, model.model_validate({
            "account_no": "UB-3001", "nid_last4": "5101", "dob": "1980-01-15",
            "bill_id": "BILL-6002", "reason": "again",
        }))
    # cannot waive a due (not overdue) bill
    with pytest.raises(ToolError):
        waive(db, model.model_validate({
            "account_no": "UB-3001", "nid_last4": "5101", "dob": "1980-01-15",
            "bill_id": "BILL-6001", "reason": "not overdue",
        }))
