from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError


def test_bank_reads(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    r = tools["get_customer"].fn(db, tools["get_customer"].args_model(customer_id="CU001"))
    assert r["customer_id"] == "CU001"
    r = tools["get_account"].fn(db, tools["get_account"].args_model(account_no="A1001001"))
    assert r["account_no"] == "A1001001"
    r = tools["get_balance"].fn(db, tools["get_balance"].args_model(account_no="A1001001"))
    assert r["balance"] == 154000
    r = tools["list_transactions"].fn(
        db, tools["list_transactions"].args_model(account_no="A1001001", limit=3)
    )
    assert r["count"] >= 1
    r = tools["get_transaction"].fn(db, tools["get_transaction"].args_model(txn_id="TXN-9001"))
    assert r["txn_id"] == "TXN-9001"
    r = tools["get_loan"].fn(db, tools["get_loan"].args_model(loan_id="LN-3001"))
    assert r["loan_id"] == "LN-3001"
    r = tools["get_fd"].fn(db, tools["get_fd"].args_model(fd_id="FD-5001"))
    assert r["fd_id"] == "FD-5001"
    r = tools["get_card"].fn(db, tools["get_card"].args_model(card_no="CARD-4001"))
    assert r["card_no"] == "CARD-4001"
    r = tools["get_charges"].fn(db, tools["get_charges"].args_model())
    assert "transfer_same_bank_fee" in r
    r = tools["verify_identity"].fn(
        db,
        tools["verify_identity"].args_model(
            customer_id="CU001", nid_last4="4821", dob="1991-04-12"
        ),
    )
    assert r["verified"] is True


def test_bank_transfer(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    ident = {"customer_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12"}
    r = tools["transfer"].fn(
        db,
        tools["transfer"].args_model(
            **ident, from_account="A1001001", to_account="A1002001", amount=1000
        ),
    )
    assert r["ok"] is True
    assert r["new_balance"] == 153000
    # same account
    with pytest.raises(ToolError):
        tools["transfer"].fn(
            db,
            tools["transfer"].args_model(
                **ident, from_account="A1001001", to_account="A1001001", amount=100
            ),
        )
    # min balance breach
    with pytest.raises(ToolError):
        tools["transfer"].fn(
            db,
            tools["transfer"].args_model(
                **ident, from_account="A1001001", to_account="A1002001", amount=153500
            ),
        )
    # dormant source
    with pytest.raises(ToolError):
        tools["transfer"].fn(
            db,
            tools["transfer"].args_model(
                customer_id="CU005",
                nid_last4="2233",
                dob="1972-09-09",
                from_account="A1005001",
                to_account="A1001001",
                amount=100,
            ),
        )
    # identity fail
    with pytest.raises(ToolError):
        tools["transfer"].fn(
            db,
            tools["transfer"].args_model(
                customer_id="CU001",
                nid_last4="0000",
                dob="1991-04-12",
                from_account="A1001001",
                to_account="A1002001",
                amount=100,
            ),
        )
    # ownership
    with pytest.raises(ToolError):
        tools["transfer"].fn(
            db,
            tools["transfer"].args_model(
                **ident, from_account="A1002001", to_account="A1001001", amount=100
            ),
        )


def test_bank_pay_loan_emi(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    ident = {"customer_id": "CU003", "nid_last4": "1190", "dob": "1979-01-25"}
    r = tools["pay_loan_emi"].fn(
        db,
        tools["pay_loan_emi"].args_model(
            **ident, loan_id="LN-3002", account_no="A1003001", amount=6200
        ),
    )
    assert r["ok"] is True
    assert r["loan"]["status"] == "current"
    # amount > outstanding
    with pytest.raises(ToolError):
        tools["pay_loan_emi"].fn(
            db,
            tools["pay_loan_emi"].args_model(
                **ident, loan_id="LN-3002", account_no="A1003001", amount=999999
            ),
        )
    # loan not owned
    with pytest.raises(ToolError):
        tools["pay_loan_emi"].fn(
            db,
            tools["pay_loan_emi"].args_model(
                **ident, loan_id="LN-3001", account_no="A1003001", amount=100
            ),
        )
    # min balance
    with pytest.raises(ToolError):
        tools["pay_loan_emi"].fn(
            db,
            tools["pay_loan_emi"].args_model(
                **ident, loan_id="LN-3002", account_no="A1003001", amount=8500
            ),
        )
    # missing loan
    with pytest.raises(ToolError):
        tools["pay_loan_emi"].fn(
            db,
            tools["pay_loan_emi"].args_model(
                **ident, loan_id="LN-9999", account_no="A1003001", amount=100
            ),
        )


def test_bank_open_fd(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    ident = {"customer_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17"}
    r = tools["open_fd"].fn(
        db,
        tools["open_fd"].args_model(**ident, account_no="A1004001", amount=50000, tenure_months=12),
    )
    assert r["ok"] is True
    assert r["fd"]["rate"] == 7.0
    # min amount
    with pytest.raises(ToolError):
        tools["open_fd"].fn(
            db,
            tools["open_fd"].args_model(
                **ident, account_no="A1004001", amount=5000, tenure_months=12
            ),
        )
    # min balance breach
    with pytest.raises(ToolError):
        tools["open_fd"].fn(
            db,
            tools["open_fd"].args_model(
                **ident, account_no="A1004001", amount=274500, tenure_months=12
            ),
        )
    # unsupported tenure (pydantic rejects)
    with pytest.raises(ValueError):
        tools["open_fd"].fn(
            db,
            tools["open_fd"].args_model(
                **ident, account_no="A1004001", amount=10000, tenure_months=7
            ),
        )
    # dormant
    with pytest.raises(ToolError):
        tools["open_fd"].fn(
            db,
            tools["open_fd"].args_model(
                customer_id="CU005",
                nid_last4="2233",
                dob="1972-09-09",
                account_no="A1005001",
                amount=10000,
                tenure_months=12,
            ),
        )


def test_bank_close_fd(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    ident = {"customer_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12"}
    # matured? FD-5002 is matured; close it
    ident4 = {"customer_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17"}
    r = tools["close_fd"].fn(
        db, tools["close_fd"].args_model(**ident4, fd_id="FD-5002", account_no="A1004001")
    )
    assert r["ok"] is True
    assert r["penalty"] == 0
    # early close FD-5001 (active, before maturity)
    r2 = tools["close_fd"].fn(
        db, tools["close_fd"].args_model(**ident, fd_id="FD-5001", account_no="A1001001")
    )
    assert r2["penalty"] == 2000
    # already closed
    with pytest.raises(ToolError):
        tools["close_fd"].fn(
            db, tools["close_fd"].args_model(**ident, fd_id="FD-5001", account_no="A1001001")
        )
    # missing fd
    with pytest.raises(ToolError):
        tools["close_fd"].fn(
            db, tools["close_fd"].args_model(**ident, fd_id="FD-9999", account_no="A1001001")
        )
    # ownership
    with pytest.raises(ToolError):
        tools["close_fd"].fn(
            db, tools["close_fd"].args_model(**ident, fd_id="FD-5003", account_no="A1001001")
        )


def test_bank_block_card(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    ident = {"customer_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12"}
    r = tools["block_card"].fn(db, tools["block_card"].args_model(**ident, card_no="CARD-4001"))
    assert r["ok"] is True
    assert r["card"]["status"] == "blocked"
    # already blocked
    with pytest.raises(ToolError):
        tools["block_card"].fn(db, tools["block_card"].args_model(**ident, card_no="CARD-4001"))
    # card not owned
    with pytest.raises(ToolError):
        tools["block_card"].fn(db, tools["block_card"].args_model(**ident, card_no="CARD-4002"))
    # missing card
    with pytest.raises(ToolError):
        tools["block_card"].fn(db, tools["block_card"].args_model(**ident, card_no="CARD-9999"))


def test_bank_cheque_book(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    ident = {"customer_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12"}
    r = tools["request_cheque_book"].fn(
        db, tools["request_cheque_book"].args_model(**ident, account_no="A1001001", leaves=25)
    )
    assert r["ok"] is True
    assert r["eta"] == "5 working days"
    # invalid leaves
    with pytest.raises(ValueError):
        tools["request_cheque_book"].fn(
            db, tools["request_cheque_book"].args_model(**ident, account_no="A1001001", leaves=15)
        )
    # dormant
    with pytest.raises(ToolError):
        tools["request_cheque_book"].fn(
            db,
            tools["request_cheque_book"].args_model(
                customer_id="CU005",
                nid_last4="2233",
                dob="1972-09-09",
                account_no="A1005001",
                leaves=10,
            ),
        )


def test_bank_dispute_charge(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    ident = {"customer_id": "CU003", "nid_last4": "1190", "dob": "1979-01-25"}
    r = tools["dispute_charge"].fn(
        db, tools["dispute_charge"].args_model(**ident, txn_id="TXN-9005", reason="not recognised")
    )
    assert r["ok"] is True
    # duplicate
    with pytest.raises(ToolError):
        tools["dispute_charge"].fn(
            db, tools["dispute_charge"].args_model(**ident, txn_id="TXN-9005", reason="x")
        )
    # non-charge txn
    with pytest.raises(ToolError):
        tools["dispute_charge"].fn(
            db,
            tools["dispute_charge"].args_model(
                customer_id="CU001",
                nid_last4="4821",
                dob="1991-04-12",
                txn_id="TXN-9001",
                reason="x",
            ),
        )
    # ownership
    with pytest.raises(ToolError):
        tools["dispute_charge"].fn(
            db,
            tools["dispute_charge"].args_model(
                customer_id="CU001",
                nid_last4="4821",
                dob="1991-04-12",
                txn_id="TXN-9005",
                reason="x",
            ),
        )
    # missing txn
    with pytest.raises(ToolError):
        tools["dispute_charge"].fn(
            db, tools["dispute_charge"].args_model(**ident, txn_id="TXN-9999", reason="x")
        )


def test_bank_missing_entities(bank, fresh_bank):
    db = fresh_bank
    tools = bank.tools
    with pytest.raises(ToolError):
        tools["get_account"].fn(db, tools["get_account"].args_model(account_no="NOPE"))
    with pytest.raises(ToolError):
        tools["get_transaction"].fn(db, tools["get_transaction"].args_model(txn_id="NOPE"))
    with pytest.raises(ToolError):
        tools["get_loan"].fn(db, tools["get_loan"].args_model(loan_id="NOPE"))
    with pytest.raises(ToolError):
        tools["get_fd"].fn(db, tools["get_fd"].args_model(fd_id="NOPE"))
    with pytest.raises(ToolError):
        tools["get_card"].fn(db, tools["get_card"].args_model(card_no="NOPE"))
    with pytest.raises(ToolError):
        tools["get_customer"].fn(db, tools["get_customer"].args_model(customer_id="NOPE"))
    r = tools["verify_identity"].fn(
        db,
        tools["verify_identity"].args_model(
            customer_id="CU001", nid_last4="0000", dob="1991-04-12"
        ),
    )
    assert r["verified"] is False
    # card fee txn dispute allowed
    ident = {"customer_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17"}
    r = tools["dispute_charge"].fn(
        db, tools["dispute_charge"].args_model(**ident, txn_id="TXN-9006", reason="x")
    )
    assert r["ok"] is True
