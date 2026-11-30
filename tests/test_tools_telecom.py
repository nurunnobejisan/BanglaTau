from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError


def test_telecom_reads(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    r = tools["get_subscriber"].fn(db, tools["get_subscriber"].args_model(msisdn="01910000101"))
    assert r["msisdn"] == "01910000101"
    r = tools["get_balance"].fn(db, tools["get_balance"].args_model(msisdn="01910000101"))
    assert "balance" in r
    r = tools["list_plans"].fn(db, tools["list_plans"].args_model())
    assert "plans" in r
    r = tools["list_packs"].fn(db, tools["list_packs"].args_model())
    assert "packs" in r
    r = tools["get_bill"].fn(db, tools["get_bill"].args_model(bill_id="B-7001"))
    assert r["bill_id"] == "B-7001"
    r = tools["list_bills"].fn(db, tools["list_bills"].args_model(msisdn="01910000103"))
    assert r["count"] >= 1
    r = tools["check_roaming"].fn(db, tools["check_roaming"].args_model(msisdn="01910000102"))
    assert "eligible" in r
    r = tools["list_recharges"].fn(db, tools["list_recharges"].args_model(msisdn="01910000101"))
    assert r["count"] >= 1
    r = tools["verify_identity"].fn(
        db,
        tools["verify_identity"].args_model(
            msisdn="01910000101", nid_last4="4821", dob="1991-04-12"
        ),
    )
    assert r["verified"] is True


def test_telecom_recharge(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    r = tools["recharge"].fn(
        db, tools["recharge"].args_model(msisdn="01910000105", amount=100, method="shaplapay")
    )
    assert r["ok"] is True
    assert r["status"] == "active"  # reactivated
    # blocked number
    # suspended reactivation threshold not met
    dbx = telecom.fresh_db()
    r2 = tools["recharge"].fn(
        dbx, tools["recharge"].args_model(msisdn="01910000104", amount=10, method="shaplapay")
    )
    assert r2["status"] == "suspended"
    # amount out of range
    with pytest.raises(ValueError):
        tools["recharge"].fn(
            dbx, tools["recharge"].args_model(msisdn="01910000101", amount=5, method="shaplapay")
        )
    with pytest.raises(ValueError):
        tools["recharge"].fn(
            dbx, tools["recharge"].args_model(msisdn="01910000101", amount=6000, method="shaplapay")
        )
    # blocked sim
    dbx2 = telecom.fresh_db()
    dbx2["subscribers"][0]["status"] = "blocked"
    with pytest.raises(ToolError):
        tools["recharge"].fn(
            dbx2, tools["recharge"].args_model(msisdn="01910000101", amount=100, method="shaplapay")
        )


def test_telecom_buy_pack(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    r = tools["buy_pack"].fn(
        db, tools["buy_pack"].args_model(msisdn="01910000102", pack_code="PK-COMBO-3GB")
    )
    assert r["ok"] is True
    # insufficient balance
    with pytest.raises(ToolError):
        tools["buy_pack"].fn(
            db, tools["buy_pack"].args_model(msisdn="01910000105", pack_code="PK-COMBO-3GB")
        )
    # inactive number
    with pytest.raises(ToolError):
        tools["buy_pack"].fn(
            db, tools["buy_pack"].args_model(msisdn="01910000104", pack_code="PK-DATA-1GB")
        )
    # roaming-only without roaming
    with pytest.raises(ToolError):
        tools["buy_pack"].fn(
            db, tools["buy_pack"].args_model(msisdn="01910000107", pack_code="PK-ROAM-7D")
        )
    # missing pack
    with pytest.raises(ToolError):
        tools["buy_pack"].fn(
            db, tools["buy_pack"].args_model(msisdn="01910000102", pack_code="NOPE")
        )
    # roaming-only with roaming enabled works
    db2 = telecom.fresh_db()
    db2["subscribers"][1]["roaming_enabled"] = True
    db2["subscribers"][1]["balance"] = 5000
    r2 = tools["buy_pack"].fn(
        db2, tools["buy_pack"].args_model(msisdn="01910000102", pack_code="PK-ROAM-7D")
    )
    assert r2["ok"] is True


def test_telecom_pay_bill(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    ident = {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14"}
    r = tools["pay_bill"].fn(
        db, tools["pay_bill"].args_model(**ident, bill_id="B-7003", amount=599, method="shaplapay")
    )
    assert r["ok"] is True
    assert r["bill"]["status"] == "paid"
    # already paid
    with pytest.raises(ToolError):
        tools["pay_bill"].fn(
            db,
            tools["pay_bill"].args_model(**ident, bill_id="B-7003", amount=599, method="shaplapay"),
        )
    # wrong amount
    with pytest.raises(ToolError):
        tools["pay_bill"].fn(
            db,
            tools["pay_bill"].args_model(
                msisdn="01910000103",
                nid_last4="1190",
                dob="1979-01-25",
                bill_id="B-7001",
                amount=100,
                method="shaplapay",
            ),
        )
    # ownership
    with pytest.raises(ToolError):
        tools["pay_bill"].fn(
            db,
            tools["pay_bill"].args_model(
                msisdn="01910000101",
                nid_last4="4821",
                dob="1991-04-12",
                bill_id="B-7001",
                amount=799,
                method="shaplapay",
            ),
        )
    # identity fail
    with pytest.raises(ToolError):
        tools["pay_bill"].fn(
            db,
            tools["pay_bill"].args_model(
                msisdn="01910000103",
                nid_last4="0000",
                dob="1979-01-25",
                bill_id="B-7001",
                amount=799,
                method="shaplapay",
            ),
        )


def test_telecom_change_plan(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    ident = {"msisdn": "01910000101", "nid_last4": "4821", "dob": "1991-04-12"}
    r = tools["change_plan"].fn(
        db, tools["change_plan"].args_model(**ident, plan_code="PLN-PRE-PLUS")
    )
    assert r["ok"] is True
    assert r["effective"] == "next billing cycle"
    # same plan
    with pytest.raises(ToolError):
        tools["change_plan"].fn(
            db, tools["change_plan"].args_model(**ident, plan_code="PLN-PRE-PLUS")
        )
    # missing plan
    with pytest.raises(ToolError):
        tools["change_plan"].fn(db, tools["change_plan"].args_model(**ident, plan_code="NOPE"))
    # inactive
    with pytest.raises(ToolError):
        tools["change_plan"].fn(
            db,
            tools["change_plan"].args_model(
                msisdn="01910000104", nid_last4="5566", dob="1990-06-17", plan_code="PLN-PRE-PLUS"
            ),
        )
    # identity fail
    with pytest.raises(ToolError):
        tools["change_plan"].fn(
            db,
            tools["change_plan"].args_model(
                msisdn="01910000101", nid_last4="0000", dob="1991-04-12", plan_code="PLN-PRE-PLUS"
            ),
        )


def test_telecom_replace_sim(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    ident = {"msisdn": "01910000101", "nid_last4": "4821", "dob": "1991-04-12"}
    # damaged - no GD needed
    r = tools["replace_sim"].fn(
        db, tools["replace_sim"].args_model(**ident, reason="damaged", gd_number="")
    )
    assert r["ok"] is True
    assert r["fee"] == 200
    # lost without GD
    with pytest.raises(ToolError):
        tools["replace_sim"].fn(
            db,
            tools["replace_sim"].args_model(
                msisdn="01910000108",
                nid_last4="6677",
                dob="1968-07-07",
                reason="lost",
                gd_number="",
            ),
        )
    # lost with GD
    r2 = tools["replace_sim"].fn(
        db,
        tools["replace_sim"].args_model(
            msisdn="01910000108",
            nid_last4="6677",
            dob="1968-07-07",
            reason="lost",
            gd_number="GD-123",
        ),
    )
    assert r2["ok"] is True
    # insufficient balance
    db2 = telecom.fresh_db()
    db2["subscribers"][0]["balance"] = 50
    with pytest.raises(ToolError):
        tools["replace_sim"].fn(
            db2,
            tools["replace_sim"].args_model(
                msisdn="01910000101",
                nid_last4="4821",
                dob="1991-04-12",
                reason="damaged",
                gd_number="",
            ),
        )


def test_telecom_enable_roaming(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    ident = {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30"}
    r = tools["enable_roaming"].fn(db, tools["enable_roaming"].args_model(**ident))
    assert r["ok"] is True
    assert r["roaming_enabled"] is True
    # already enabled
    with pytest.raises(ToolError):
        tools["enable_roaming"].fn(db, tools["enable_roaming"].args_model(**ident))
    # overdue bill blocks
    with pytest.raises(ToolError):
        tools["enable_roaming"].fn(
            db,
            tools["enable_roaming"].args_model(
                msisdn="01910000103", nid_last4="1190", dob="1979-01-25"
            ),
        )
    # insufficient balance
    db2 = telecom.fresh_db()
    db2["subscribers"][6]["balance"] = 100
    with pytest.raises(ToolError):
        tools["enable_roaming"].fn(
            db2,
            tools["enable_roaming"].args_model(
                msisdn="01910000107", nid_last4="3344", dob="1995-12-30"
            ),
        )
    # inactive
    with pytest.raises(ToolError):
        tools["enable_roaming"].fn(
            db,
            tools["enable_roaming"].args_model(
                msisdn="01910000104", nid_last4="5566", dob="1990-06-17"
            ),
        )
    # identity fail
    with pytest.raises(ToolError):
        tools["enable_roaming"].fn(
            db,
            tools["enable_roaming"].args_model(
                msisdn="01910000107", nid_last4="0000", dob="1995-12-30"
            ),
        )


def test_telecom_block_sim(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    ident = {"msisdn": "01910000108", "nid_last4": "6677", "dob": "1968-07-07"}
    r = tools["block_sim"].fn(db, tools["block_sim"].args_model(**ident))
    assert r["status"] == "blocked"
    with pytest.raises(ToolError):
        tools["block_sim"].fn(db, tools["block_sim"].args_model(**ident))
    # identity fail
    with pytest.raises(ToolError):
        tools["block_sim"].fn(
            db,
            tools["block_sim"].args_model(msisdn="01910000108", nid_last4="0000", dob="1968-07-07"),
        )


def test_telecom_open_ticket(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    ident = {"msisdn": "01910000101", "nid_last4": "4821", "dob": "1991-04-12"}
    r = tools["open_ticket"].fn(
        db, tools["open_ticket"].args_model(**ident, subject="help", details="d")
    )
    assert r["ok"] is True
    assert "ticket_id" in r
    with pytest.raises(ToolError):
        tools["open_ticket"].fn(
            db, tools["open_ticket"].args_model(**ident, subject=" ", details="d")
        )
    with pytest.raises(ToolError):
        tools["open_ticket"].fn(
            db,
            tools["open_ticket"].args_model(
                msisdn="01910000101", nid_last4="0000", dob="1991-04-12", subject="help"
            ),
        )


def test_telecom_missing_entities(telecom, fresh_telecom):
    db = fresh_telecom
    tools = telecom.tools
    with pytest.raises(ToolError):
        tools["get_subscriber"].fn(db, tools["get_subscriber"].args_model(msisdn="NOPE"))
    with pytest.raises(ToolError):
        tools["get_bill"].fn(db, tools["get_bill"].args_model(bill_id="NOPE"))
    with pytest.raises(ToolError):
        tools["list_bills"].fn(db, tools["list_bills"].args_model(msisdn="NOPE"))
    r = tools["verify_identity"].fn(
        db,
        tools["verify_identity"].args_model(
            msisdn="01910000101", nid_last4="0000", dob="1991-04-12"
        ),
    )
    assert r["verified"] is False
    # check_roaming missing subscriber
    with pytest.raises(ToolError):
        tools["check_roaming"].fn(db, tools["check_roaming"].args_model(msisdn="NOPE"))
    with pytest.raises(ToolError):
        tools["list_recharges"].fn(db, tools["list_recharges"].args_model(msisdn="NOPE"))
