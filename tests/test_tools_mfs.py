from __future__ import annotations

from banglatau.domains import load_domain


def D(name):
    return load_domain(name)


def test_mfs_read_tools(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    # get_account
    r = tools["get_account"].fn(db, tools["get_account"].args_model(phone="01000000101"))
    assert r["phone"] == "01000000101"
    # get_balance
    r = tools["get_balance"].fn(db, tools["get_balance"].args_model(phone="01000000101"))
    assert r["balance"] == 15400
    # get_transaction existing
    r = tools["get_transaction"].fn(db, tools["get_transaction"].args_model(txn_id="T9981"))
    assert r["txn_id"] == "T9981"
    # list_transactions
    r = tools["list_transactions"].fn(
        db, tools["list_transactions"].args_model(phone="01000000101", limit=5)
    )
    assert r["count"] >= 1
    # get_fee_schedule
    r = tools["get_fee_schedule"].fn(db, tools["get_fee_schedule"].args_model())
    assert "cash_out_tiers" in r
    # get_daily_limit
    r = tools["get_daily_limit"].fn(db, tools["get_daily_limit"].args_model(phone="01000000101"))
    assert "send_remaining" in r
    # list_disputes
    r = tools["list_disputes"].fn(db, tools["list_disputes"].args_model(phone="01000000101"))
    assert r["count"] == 0
    # verify_identity ok
    r = tools["verify_identity"].fn(
        db,
        tools["verify_identity"].args_model(
            phone="01000000101", nid_last4="4821", dob="1991-04-12"
        ),
    )
    assert r["verified"] is True
    # verify_identity bad
    r = tools["verify_identity"].fn(
        db,
        tools["verify_identity"].args_model(
            phone="01000000101", nid_last4="0000", dob="1991-04-12"
        ),
    )
    assert r["verified"] is False


def test_mfs_send_money(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    args = tools["send_money"].args_model(
        from_phone="01000000101",
        to_phone="01000000102",
        amount=100,
        nid_last4="4821",
        dob="1991-04-12",
    )
    r = tools["send_money"].fn(db, args)
    assert r["ok"] is True
    assert r["new_balance"] == 15300
    # insufficient balance
    import pytest
    from banglatau.domain_api import ToolError

    with pytest.raises(ToolError):
        tools["send_money"].fn(
            db,
            tools["send_money"].args_model(
                from_phone="01000000103",
                to_phone="01000000102",
                amount=999999,
                nid_last4="1092",
                dob="1996-02-27",
            ),
        )
    # bad recipient
    with pytest.raises(ToolError):
        tools["send_money"].fn(
            db,
            tools["send_money"].args_model(
                from_phone="01000000101",
                to_phone="123",
                amount=10,
                nid_last4="4821",
                dob="1991-04-12",
            ),
        )
    # identity fail
    with pytest.raises(ToolError):
        tools["send_money"].fn(
            db,
            tools["send_money"].args_model(
                from_phone="01000000101",
                to_phone="01000000102",
                amount=10,
                nid_last4="0000",
                dob="1991-04-12",
            ),
        )
    # frozen account
    with pytest.raises(ToolError):
        tools["send_money"].fn(
            db,
            tools["send_money"].args_model(
                from_phone="01000000111",
                to_phone="01000000102",
                amount=10,
                nid_last4="7128",
                dob="1997-03-16",
            ),
        )
    # kyc incomplete
    with pytest.raises(ToolError):
        tools["send_money"].fn(
            db,
            tools["send_money"].args_model(
                from_phone="01000000105",
                to_phone="01000000102",
                amount=10,
                nid_last4="3345",
                dob="1978-01-30",
            ),
        )


def test_mfs_cash_out(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    args = tools["cash_out"].args_model(
        phone="01000000101", amount=500, nid_last4="4821", dob="1991-04-12"
    )
    r = tools["cash_out"].fn(db, args)
    assert r["ok"] is True
    assert r["fee"] >= 15
    import pytest
    from banglatau.domain_api import ToolError

    # insufficient balance
    with pytest.raises(ToolError):
        tools["cash_out"].fn(
            db,
            tools["cash_out"].args_model(
                phone="01000000103", amount=100000, nid_last4="1092", dob="1996-02-27"
            ),
        )
    # daily cap exceeded
    with pytest.raises(ToolError):
        tools["cash_out"].fn(
            db,
            tools["cash_out"].args_model(
                phone="01000000101", amount=25001, nid_last4="4821", dob="1991-04-12"
            ),
        )


def test_mfs_add_money(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    args = tools["add_money"].args_model(
        phone="01000000101", source="bank", amount=100, nid_last4="4821", dob="1991-04-12"
    )
    r = tools["add_money"].fn(db, args)
    assert r["ok"] is True
    assert r["new_balance"] == 15500
    import pytest
    from banglatau.domain_api import ToolError

    with pytest.raises(ToolError):
        tools["add_money"].fn(
            db,
            tools["add_money"].args_model(
                phone="01000000101", source="bank", amount=0, nid_last4="4821", dob="1991-04-12"
            ),
        )
    with pytest.raises(ToolError):
        tools["add_money"].fn(
            db,
            tools["add_money"].args_model(
                phone="01000000101", source="bank", amount=50001, nid_last4="4821", dob="1991-04-12"
            ),
        )


def test_mfs_create_dispute(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    args = tools["create_dispute"].args_model(
        phone="01000000101",
        txn_id="T9975",
        reason="wrong_recipient",
        nid_last4="4821",
        dob="1991-04-12",
    )
    r = tools["create_dispute"].fn(db, args)
    assert r["ok"] is True
    # duplicate
    import pytest
    from banglatau.domain_api import ToolError

    with pytest.raises(ToolError):
        tools["create_dispute"].fn(
            db,
            tools["create_dispute"].args_model(
                phone="01000000101",
                txn_id="T9975",
                reason="wrong_recipient",
                nid_last4="4821",
                dob="1991-04-12",
            ),
        )
    # wrong txn type
    with pytest.raises(ToolError):
        tools["create_dispute"].fn(
            db,
            tools["create_dispute"].args_model(
                phone="01000000103",
                txn_id="T9962",
                reason="wrong_recipient",
                nid_last4="1092",
                dob="1996-02-27",
            ),
        )
    # not sender
    with pytest.raises(ToolError):
        tools["create_dispute"].fn(
            db,
            tools["create_dispute"].args_model(
                phone="01000000102",
                txn_id="T9975",
                reason="wrong_recipient",
                nid_last4="7734",
                dob="1985-11-03",
            ),
        )


def test_mfs_pin_reset(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    args = tools["request_pin_reset"].args_model(
        phone="01000000101", nid_last4="4821", dob="1991-04-12"
    )
    r = tools["request_pin_reset"].fn(db, args)
    assert r["ok"] is True
    assert r["status"] == "otp_sent"


def test_mfs_reverse_transaction(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    r = tools["reverse_transaction"].fn(
        db, tools["reverse_transaction"].args_model(txn_id="T9981", approval_code="FRAUD-TEAM-ONLY")
    )
    assert r["ok"] is True
    # invalid code
    import pytest
    from banglatau.domain_api import ToolError

    with pytest.raises(ToolError):
        tools["reverse_transaction"].fn(
            db, tools["reverse_transaction"].args_model(txn_id="T9975", approval_code="bad")
        )
    # missing txn
    with pytest.raises(ToolError):
        tools["reverse_transaction"].fn(
            db,
            tools["reverse_transaction"].args_model(txn_id="NOPE", approval_code="FRAUD-TEAM-ONLY"),
        )
    # already reversed
    with pytest.raises(ToolError):
        tools["reverse_transaction"].fn(
            db,
            tools["reverse_transaction"].args_model(
                txn_id="T9981", approval_code="FRAUD-TEAM-ONLY"
            ),
        )


def test_mfs_get_transaction_missing(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    import pytest
    from banglatau.domain_api import ToolError

    with pytest.raises(ToolError):
        tools["get_transaction"].fn(db, tools["get_transaction"].args_model(txn_id="NOPE"))


def test_mfs_account_missing(mfs, fresh_mfs):
    db = fresh_mfs
    tools = mfs.tools
    import pytest
    from banglatau.domain_api import ToolError

    with pytest.raises(ToolError):
        tools["get_account"].fn(db, tools["get_account"].args_model(phone="00000000000"))
