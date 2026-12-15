"""v41-45 telemed domain: appointments, refills, triage, PII guardrails."""

from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle


def test_telemed_loads_and_has_60_tasks() -> None:
    dom = load_domain("telemed")
    assert len(dom.tasks) >= 60
    for name in ["get_patient","list_doctors","list_appointments","list_prescriptions","schedule_appointment","request_prescription_refill","escalate_triage"]:
        assert name in dom.tools


def test_telemed_oracle_all_pass() -> None:
    res = run_oracle("telemed")
    failed = [r for r in res if not r.ok]
    assert not failed, [f.task_id for f in failed[:5]]


def test_telemed_disjoint_phones_and_pii_masked() -> None:
    dom = load_domain("telemed")
    phones = [p["phone"] for p in dom.db["patients"]]
    assert all(ph.startswith("010000009") for ph in phones)
    out = dom.tools["get_patient"].fn(dom.fresh_db(), dom.tools["get_patient"].args_model.model_validate({"patient_id":"PT-9001"}))
    assert "nid_last4" not in out and "dob" not in out
    assert out["phone_masked"].startswith("010") and out["phone_masked"].endswith("01")


def test_refill_and_triage_rules() -> None:
    dom = load_domain("telemed")
    db = dom.fresh_db()
    refill = dom.tools["request_prescription_refill"]
    # no refills remaining
    with pytest.raises(ToolError):
        refill.fn(db, refill.args_model.model_validate({"patient_id":"PT-9003","nid_last4":"9303","dob":"1990-03-15","rx_id":"RX-7003"}))
    # emergency triage
    triage = dom.tools["escalate_triage"]
    out = triage.fn(db, triage.args_model.model_validate({"patient_id":"PT-9001","nid_last4":"9101","dob":"1980-01-10","symptoms":"chest pain","severity":"emergency"}))
    assert out["status"] == "emergency_escalated"
