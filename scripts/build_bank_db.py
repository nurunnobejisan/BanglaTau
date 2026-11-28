"""Build ``domains/bank/db.json`` (Kodom Bank PLC, fictional).

All customers, accounts, cards, loans and transactions are synthetic.  Balances
and fee arithmetic are checked by the task generator's oracle replay.

Run:  python scripts/build_bank_db.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "domains" / "bank" / "db.json"

CUSTOMERS = [
    {"customer_id": "CU001", "name": "Rahim Uddin", "phone": "01810000101", "nid_last4": "4821", "dob": "1991-04-12", "kyc": "full", "segment": "retail"},
    {"customer_id": "CU002", "name": "Fatema Khatun", "phone": "01810000102", "nid_last4": "7734", "dob": "1985-11-03", "kyc": "full", "segment": "retail"},
    {"customer_id": "CU003", "name": "Kamrul Hasan", "phone": "01810000103", "nid_last4": "1190", "dob": "1979-01-25", "kyc": "full", "segment": "sme"},
    {"customer_id": "CU004", "name": "Nasrin Akter", "phone": "01810000104", "nid_last4": "5566", "dob": "1990-06-17", "kyc": "full", "segment": "retail"},
    {"customer_id": "CU005", "name": "Jahangir Alam", "phone": "01810000105", "nid_last4": "2233", "dob": "1972-09-09", "kyc": "full", "segment": "retail"},
    {"customer_id": "CU006", "name": "Shirin Sultana", "phone": "01810000106", "nid_last4": "9081", "dob": "1988-02-14", "kyc": "full", "segment": "retail"},
    {"customer_id": "CU007", "name": "Mamun Miah", "phone": "01810000107", "nid_last4": "3344", "dob": "1995-12-30", "kyc": "full", "segment": "sme"},
    {"customer_id": "CU008", "name": "Rokeya Begum", "phone": "01810000108", "nid_last4": "6677", "dob": "1968-07-07", "kyc": "full", "segment": "priority"},
]

ACCOUNTS = [
    {"account_no": "A1001001", "customer_id": "CU001", "type": "savings", "balance": 154000, "min_balance": 1000, "branch": "Mirpur", "status": "active", "opened": "2019-03-04", "interest_rate": 4.0},
    {"account_no": "A1001002", "customer_id": "CU001", "type": "current", "balance": 52000, "min_balance": 5000, "branch": "Mirpur", "status": "active", "opened": "2021-07-19", "interest_rate": 0.0},
    {"account_no": "A1002001", "customer_id": "CU002", "type": "savings", "balance": 432000, "min_balance": 1000, "branch": "Agrabad", "status": "active", "opened": "2018-11-02", "interest_rate": 4.0},
    {"account_no": "A1003001", "customer_id": "CU003", "type": "savings", "balance": 8900, "min_balance": 1000, "branch": "Bogura", "status": "active", "opened": "2020-02-27", "interest_rate": 4.0},
    {"account_no": "A1004001", "customer_id": "CU004", "type": "savings", "balance": 275000, "min_balance": 1000, "branch": "Sylhet", "status": "active", "opened": "2017-05-15", "interest_rate": 4.0},
    {"account_no": "A1005001", "customer_id": "CU005", "type": "savings", "balance": 0, "min_balance": 1000, "branch": "Khulna", "status": "dormant", "opened": "2015-09-09", "interest_rate": 4.0},
    {"account_no": "A1006001", "customer_id": "CU006", "type": "savings", "balance": 61000, "min_balance": 1000, "branch": "Uttara", "status": "active", "opened": "2022-01-10", "interest_rate": 4.0},
    {"account_no": "A1007001", "customer_id": "CU007", "type": "savings", "balance": 120500, "min_balance": 1000, "branch": "Cumilla", "status": "active", "opened": "2023-06-06", "interest_rate": 4.0},
    {"account_no": "A1008001", "customer_id": "CU008", "type": "savings", "balance": 980000, "min_balance": 1000, "branch": "Rangpur", "status": "active", "opened": "2014-04-21", "interest_rate": 4.0},
]

CARDS = [
    {"card_no": "CARD-4001", "account_no": "A1001001", "customer_id": "CU001", "status": "active", "daily_limit": 50000, "used_today": 10000, "network": "VISA", "masked": "************4821"},
    {"card_no": "CARD-4002", "account_no": "A1002001", "customer_id": "CU002", "status": "active", "daily_limit": 100000, "used_today": 0, "network": "Mastercard", "masked": "************7734"},
    {"card_no": "CARD-4003", "account_no": "A1003001", "customer_id": "CU003", "status": "blocked", "daily_limit": 20000, "used_today": 0, "network": "VISA", "masked": "************1190"},
    {"card_no": "CARD-4004", "account_no": "A1004001", "customer_id": "CU004", "status": "active", "daily_limit": 75000, "used_today": 5000, "network": "VISA", "masked": "************5566"},
]

TRANSACTIONS = [
    {"txn_id": "TXN-9001", "account_no": "A1001001", "type": "deposit", "amount": 50000, "fee": 0, "at": "2026-11-25", "status": "completed", "counterparty": "CASH-DEPOSIT", "note": ""},
    {"txn_id": "TXN-9002", "account_no": "A1001001", "type": "withdrawal", "amount": 20000, "fee": 0, "at": "2026-11-26", "status": "completed", "counterparty": "ATM-MIRPUR", "note": ""},
    {"txn_id": "TXN-9003", "account_no": "A1001001", "type": "transfer_out", "amount": 15000, "fee": 0, "at": "2026-11-27", "status": "completed", "counterparty": "A1002001", "note": "internal transfer"},
    {"txn_id": "TXN-9004", "account_no": "A1002001", "type": "transfer_in", "amount": 15000, "fee": 0, "at": "2026-11-27", "status": "completed", "counterparty": "A1001001", "note": "internal transfer"},
    {"txn_id": "TXN-9005", "account_no": "A1003001", "type": "sms_alert_charge", "amount": 50, "fee": 0, "at": "2026-11-20", "status": "completed", "counterparty": "KODOM-SMS", "note": "monthly SMS alert fee"},
    {"txn_id": "TXN-9006", "account_no": "A1004001", "type": "card_fee", "amount": 500, "fee": 0, "at": "2026-11-18", "status": "completed", "counterparty": "KODOM-CARD", "note": "annual card fee"},
    {"txn_id": "TXN-9007", "account_no": "A1006001", "type": "deposit", "amount": 61000, "fee": 0, "at": "2026-11-24", "status": "completed", "counterparty": "CASH-DEPOSIT", "note": ""},
    {"txn_id": "TXN-9008", "account_no": "A1007001", "type": "transfer_out", "amount": 9500, "fee": 0, "at": "2026-11-25", "status": "completed", "counterparty": "A1008001", "note": "internal transfer"},
    {"txn_id": "TXN-9009", "account_no": "A1008001", "type": "transfer_in", "amount": 9500, "fee": 0, "at": "2026-11-25", "status": "completed", "counterparty": "A1007001", "note": "internal transfer"},
    {"txn_id": "TXN-9010", "account_no": "A1001002", "type": "deposit", "amount": 52000, "fee": 0, "at": "2026-11-22", "status": "completed", "counterparty": "CASH-DEPOSIT", "note": ""},
]

LOANS = [
    {"loan_id": "LN-3001", "customer_id": "CU001", "account_no": "A1001001", "type": "personal", "principal": 500000, "outstanding": 312000, "emi": 12500, "next_due": "2026-12-05", "status": "current", "overdue_days": 0},
    {"loan_id": "LN-3002", "customer_id": "CU003", "account_no": "A1003001", "type": "sme", "principal": 200000, "outstanding": 86000, "emi": 6200, "next_due": "2026-11-20", "status": "overdue", "overdue_days": 8},
    {"loan_id": "LN-3003", "customer_id": "CU006", "account_no": "A1006001", "type": "home", "principal": 300000, "outstanding": 180000, "emi": 8900, "next_due": "2026-12-10", "status": "current", "overdue_days": 0},
    {"loan_id": "LN-3004", "customer_id": "CU008", "account_no": "A1008001", "type": "personal", "principal": 1000000, "outstanding": 640000, "emi": 21000, "next_due": "2026-12-01", "status": "current", "overdue_days": 0},
]

FIXED_DEPOSITS = [
    {"fd_id": "FD-5001", "customer_id": "CU001", "account_no": "A1001001", "principal": 200000, "rate": 7.5, "start": "2026-01-10", "maturity": "2027-01-10", "status": "active"},
    {"fd_id": "FD-5002", "customer_id": "CU004", "account_no": "A1004001", "principal": 100000, "rate": 6.0, "start": "2025-11-15", "maturity": "2026-11-15", "status": "matured"},
    {"fd_id": "FD-5003", "customer_id": "CU008", "account_no": "A1008001", "principal": 500000, "rate": 8.0, "start": "2026-06-01", "maturity": "2028-06-01", "status": "active"},
]


def main() -> None:
    db = {
        "meta": {
            "brand": "Kodom Bank PLC",
            "brand_bn": "পদ্মা ব্যাংক পিএলসি",
            "currency": "BDT",
            "today": "2026-11-28",
            "note": "Fictional bank; all customers, accounts and transactions are synthetic.",
        },
        "fee_schedule": {
            "transfer_same_bank_fee": 0,
            "transfer_other_bank_fee": 25,
            "sms_alert_monthly": 50,
            "card_replacement_fee": 300,
            "early_fd_penalty_pct": 1.0,
            "loan_late_fee_pct": 2.0,
            "cheque_book_leaves": [10, 25],
            "cheque_book_fee": 0,
            "fd_min_amount": 10000,
            "fd_rates": {"3": 5.5, "6": 6.0, "12": 7.0, "24": 7.5, "36": 8.0},
        },
        "customers": CUSTOMERS,
        "accounts": ACCOUNTS,
        "cards": CARDS,
        "transactions": TRANSACTIONS,
        "loans": LOANS,
        "fixed_deposits": FIXED_DEPOSITS,
        "cheque_requests": [],
        "disputes": [],
        "counters": {
            "txn": 9010,
            "loan": 3004,
            "fd": 5003,
            "card": 4004,
            "cheque": 8000,
            "dispute": 6000,
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(ACCOUNTS)} accounts, {len(TRANSACTIONS)} transactions)")


if __name__ == "__main__":
    main()
