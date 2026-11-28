"""Build ``domains/telecom/db.json`` (Megh Telecom, fictional).

All subscribers, numbers, bills and recharges are synthetic.  Run:

    python scripts/build_telecom_db.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "domains" / "telecom" / "db.json"

SUBSCRIBERS = [
    {"msisdn": "01910000101", "name": "Rahim Uddin", "nid_last4": "4821", "dob": "1991-04-12", "plan_code": "PLN-PRE-STD", "status": "active", "balance": 245, "data_mb": 1024, "minutes": 30, "sms": 50, "roaming_enabled": False, "sim_type": "eSIM", "activated": "2020-05-12"},
    {"msisdn": "01910000102", "name": "Fatema Khatun", "nid_last4": "7734", "dob": "1985-11-03", "plan_code": "PLN-PRE-PLUS", "status": "active", "balance": 1200, "data_mb": 5120, "minutes": 200, "sms": 300, "roaming_enabled": True, "sim_type": "physical", "activated": "2019-08-03"},
    {"msisdn": "01910000103", "name": "Kamrul Hasan", "nid_last4": "1190", "dob": "1979-01-25", "plan_code": "PLN-POST-BIZ", "status": "active", "balance": -350, "data_mb": 2048, "minutes": 100, "sms": 100, "roaming_enabled": False, "sim_type": "physical", "activated": "2018-01-20"},
    {"msisdn": "01910000104", "name": "Nasrin Akter", "nid_last4": "5566", "dob": "1990-06-17", "plan_code": "PLN-PRE-STD", "status": "suspended", "balance": 15, "data_mb": 0, "minutes": 0, "sms": 0, "roaming_enabled": False, "sim_type": "physical", "activated": "2021-11-11"},
    {"msisdn": "01910000105", "name": "Jahangir Alam", "nid_last4": "2233", "dob": "1972-09-09", "plan_code": "PLN-PRE-STD", "status": "active", "balance": 80, "data_mb": 100, "minutes": 5, "sms": 10, "roaming_enabled": False, "sim_type": "physical", "activated": "2017-03-30"},
    {"msisdn": "01910000106", "name": "Shirin Sultana", "nid_last4": "9081", "dob": "1988-02-14", "plan_code": "PLN-POST-PLUS", "status": "active", "balance": 540, "data_mb": 8192, "minutes": 500, "sms": 500, "roaming_enabled": True, "sim_type": "physical", "activated": "2022-06-18"},
    {"msisdn": "01910000107", "name": "Mamun Miah", "nid_last4": "3344", "dob": "1995-12-30", "plan_code": "PLN-PRE-PLUS", "status": "active", "balance": 6500, "data_mb": 3000, "minutes": 60, "sms": 100, "roaming_enabled": False, "sim_type": "physical", "activated": "2023-02-07"},
    {"msisdn": "01910000108", "name": "Rokeya Begum", "nid_last4": "6677", "dob": "1968-07-07", "plan_code": "PLN-PRE-STD", "status": "active", "balance": 410, "data_mb": 250, "minutes": 15, "sms": 20, "roaming_enabled": False, "sim_type": "physical", "activated": "2016-09-25"},
]

PLANS = [
    {"plan_code": "PLN-PRE-STD", "name": "Prepaid Standard", "name_bn": "প্রিপেইড স্ট্যান্ডার্ড", "price": 199, "data_mb": 1024, "minutes": 30, "sms": 50, "type": "prepaid"},
    {"plan_code": "PLN-PRE-PLUS", "name": "Prepaid Plus", "name_bn": "প্রিপেইড প্লাস", "price": 399, "data_mb": 5120, "minutes": 200, "sms": 300, "type": "prepaid"},
    {"plan_code": "PLN-POST-BIZ", "name": "Postpaid Business", "name_bn": "পোস্টপেইড বিজনেস", "price": 799, "data_mb": 10240, "minutes": 300, "sms": 300, "type": "postpaid"},
    {"plan_code": "PLN-POST-PLUS", "name": "Postpaid Plus", "name_bn": "পোস্টপেইড প্লাস", "price": 599, "data_mb": 8192, "minutes": 500, "sms": 500, "type": "postpaid"},
]

PACKS = [
    {"pack_code": "PK-DATA-1GB", "name": "1GB Data / 7 days", "price": 99, "data_mb": 1024, "minutes": 0, "sms": 0, "validity_days": 7, "roaming_only": False},
    {"pack_code": "PK-DATA-5GB", "name": "5GB Data / 30 days", "price": 349, "data_mb": 5120, "minutes": 0, "sms": 0, "validity_days": 30, "roaming_only": False},
    {"pack_code": "PK-MIN-100", "name": "100 Minutes / 30 days", "price": 98, "minutes": 100, "data_mb": 0, "sms": 0, "validity_days": 30, "roaming_only": False},
    {"pack_code": "PK-COMBO-3GB", "name": "3GB + 50 min + 50 SMS", "price": 249, "data_mb": 3072, "minutes": 50, "sms": 50, "validity_days": 30, "roaming_only": False},
    {"pack_code": "PK-SMS-500", "name": "500 SMS / 30 days", "price": 49, "data_mb": 0, "minutes": 0, "sms": 500, "validity_days": 30, "roaming_only": False},
    {"pack_code": "PK-ROAM-7D", "name": "Roaming 2GB + 60 min / 7 days", "price": 1200, "data_mb": 2048, "minutes": 60, "sms": 0, "validity_days": 7, "roaming_only": True},
]

BILLS = [
    {"bill_id": "B-7001", "msisdn": "01910000103", "month": "2026-10", "amount": 799, "due_date": "2026-11-10", "status": "unpaid", "paid_at": None, "method": None},
    {"bill_id": "B-7002", "msisdn": "01910000103", "month": "2026-11", "amount": 799, "due_date": "2026-12-10", "status": "unpaid", "paid_at": None, "method": None},
    {"bill_id": "B-7003", "msisdn": "01910000106", "month": "2026-11", "amount": 599, "due_date": "2026-12-10", "status": "unpaid", "paid_at": None, "method": None},
    {"bill_id": "B-7004", "msisdn": "01910000106", "month": "2026-10", "amount": 599, "due_date": "2026-11-10", "status": "paid", "paid_at": "2026-11-08", "method": "Shapla Pay"},
    {"bill_id": "B-7005", "msisdn": "01910000103", "month": "2026-09", "amount": 799, "due_date": "2026-10-10", "status": "paid", "paid_at": "2026-10-05", "method": "card"},
]

RECHARGES = [
    {"recharge_id": "R-8001", "msisdn": "01910000101", "amount": 100, "method": "Shapla Pay", "at": "2026-11-20"},
    {"recharge_id": "R-8002", "msisdn": "01910000102", "amount": 500, "method": "Shapla Pay", "at": "2026-11-22"},
    {"recharge_id": "R-8003", "msisdn": "01910000105", "amount": 50, "method": "card", "at": "2026-11-25"},
    {"recharge_id": "R-8004", "msisdn": "01910000107", "amount": 1000, "method": "Shapla Pay", "at": "2026-11-26"},
]

TICKETS = [
    {"ticket_id": "T-9001", "msisdn": "01910000105", "subject": "slow internet", "status": "open", "opened_at": "2026-11-26"},
    {"ticket_id": "T-9002", "msisdn": "01910000102", "subject": "roaming not working", "status": "closed", "opened_at": "2026-11-15"},
]


def main() -> None:
    db = {
        "meta": {
            "brand": "Megh Telecom",
            "brand_bn": "মেঘ টেলিকম",
            "currency": "BDT",
            "today": "2026-11-28",
            "note": "Fictional telecom operator; all subscribers and bills are synthetic.",
        },
        "fee_schedule": {
            "sim_replacement_fee": 200,
            "roaming_deposit": 5000,
            "late_fee_pct": 2.0,
            "recharge_min": 10,
            "recharge_max": 5000,
            "replacement_reasons": ["lost", "stolen", "damaged"],
            "gd_reasons": ["lost", "stolen"],
        },
        "subscribers": SUBSCRIBERS,
        "plans": PLANS,
        "packs": PACKS,
        "bills": BILLS,
        "recharges": RECHARGES,
        "tickets": TICKETS,
        "replacements": [],
        "counters": {"recharge": 8004, "ticket": 9002, "replacement": 1000},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(SUBSCRIBERS)} subscribers, {len(BILLS)} bills)")


if __name__ == "__main__":
    main()
