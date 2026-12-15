"""v32-34 eticket domain: booking, refund windows, seat changes."""

from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle


def test_eticket_loads_and_has_60_tasks() -> None:
    dom = load_domain("eticket")
    assert len(dom.tasks) >= 60
    for name in ["get_booking","get_trip","list_bookings","list_available_seats","change_seat","request_refund"]:
        assert name in dom.tools


def test_eticket_oracle_all_pass() -> None:
    res = run_oracle("eticket")
    failed = [r for r in res if not r.ok]
    assert not failed, [f.task_id for f in failed[:5]]


def test_eticket_disjoint_1xx_phones() -> None:
    dom = load_domain("eticket")
    phones = [p["phone"] for p in dom.db["passengers"]]
    assert all(ph.startswith("010000008") for ph in phones)


def test_seat_change_rules() -> None:
    dom = load_domain("eticket")
    db = dom.fresh_db()
    fn = dom.tools["change_seat"].fn
    M = dom.tools["change_seat"].args_model
    out = fn(db, M.model_validate({"passenger_id":"PS-1001","nid_last4":"8101","dob":"1987-01-01","booking_id":"BK-3001","new_seat":"A3"}))
    assert out["ok"] is True and out["new_seat"] == "A3"
    # seat now taken
    with pytest.raises(ToolError):
        fn(db, M.model_validate({"passenger_id":"PS-1002","nid_last4":"8202","dob":"1992-02-02","booking_id":"BK-3002","new_seat":"A3"}))
    # wrong KYC
    with pytest.raises(ToolError):
        fn(dom.fresh_db(), M.model_validate({"passenger_id":"PS-1001","nid_last4":"0000","dob":"1987-01-01","booking_id":"BK-3001","new_seat":"A4"}))


def test_refund_window_and_release() -> None:
    dom = load_domain("eticket")
    db = dom.fresh_db()
    fn = dom.tools["request_refund"].fn
    M = dom.tools["request_refund"].args_model
    out = fn(db, M.model_validate({"passenger_id":"PS-1001","nid_last4":"8101","dob":"1987-01-01","booking_id":"BK-3001","reason":"plan changed"}))
    assert out["ok"] is True
    assert out["refunded_bdt"] == 800  # 100% of 800
    # cannot refund again
    with pytest.raises(ToolError):
        fn(db, M.model_validate({"passenger_id":"PS-1001","nid_last4":"8101","dob":"1987-01-01","booking_id":"BK-3001","reason":"again"}))
