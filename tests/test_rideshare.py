"""v29-31 rideshare domain: fare disputes, promo eligibility, cancellation penalties."""

from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle


def test_rideshare_loads_and_has_60_tasks() -> None:
    dom = load_domain("rideshare")
    assert len(dom.tasks) >= 60
    for name in ["get_rider","get_trip","list_trips","check_promo_eligibility","file_fare_dispute","apply_cancellation_penalty"]:
        assert name in dom.tools


def test_rideshare_oracle_all_pass() -> None:
    res = run_oracle("rideshare")
    failed = [r for r in res if not r.ok]
    assert not failed, [f.task_id for f in failed[:5]]


def test_rideshare_disjoint_1xx_phones() -> None:
    dom = load_domain("rideshare")
    phones = [r["phone"] for r in dom.db["riders"]]
    assert all(p.startswith("010000006") for p in phones)


def test_promo_eligibility_rules() -> None:
    dom = load_domain("rideshare")
    fn = dom.tools["check_promo_eligibility"].fn
    M = dom.tools["check_promo_eligibility"].args_model
    ok = fn(dom.fresh_db(), M.model_validate({"base_fare_bdt":300,"promo_code":"PROMO10"}))
    assert ok["eligible"] is True and ok["discount_bdt"] == 30
    inactive = fn(dom.fresh_db(), M.model_validate({"base_fare_bdt":300,"promo_code":"OLD50"}))
    assert inactive["eligible"] is False
    low = fn(dom.fresh_db(), M.model_validate({"base_fare_bdt":100,"promo_code":"PROMO10"}))
    assert low["eligible"] is False


def test_dispute_and_penalty_rules() -> None:
    dom = load_domain("rideshare")
    dispute = dom.tools["file_fare_dispute"]
    penalty = dom.tools["apply_cancellation_penalty"]
    db = dom.fresh_db()
    # dispute completed trip
    out = dispute.fn(db, dispute.args_model.model_validate({"rider_id":"RD-7001","nid_last4":"3101","dob":"1988-02-11","trip_id":"TR-9001","reason":"overcharged"}))
    assert out["ok"] is True
    # duplicate dispute blocked
    with pytest.raises(ToolError):
        dispute.fn(db, dispute.args_model.model_validate({"rider_id":"RD-7001","nid_last4":"3101","dob":"1988-02-11","trip_id":"TR-9001","reason":"again"}))
    # penalty on driver-cancelled trip
    db2 = dom.fresh_db()
    out2 = penalty.fn(db2, penalty.args_model.model_validate({"rider_id":"RD-7002","nid_last4":"3202","dob":"1993-05-22","trip_id":"TR-9004"}))
    assert out2["credit_bdt"] == 50
    with pytest.raises(ToolError):
        penalty.fn(db2, penalty.args_model.model_validate({"rider_id":"RD-7002","nid_last4":"3202","dob":"1993-05-22","trip_id":"TR-9004"}))
