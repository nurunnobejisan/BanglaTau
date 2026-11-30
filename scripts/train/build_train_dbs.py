"""Build fresh, synthetic DBs for BanglaTau-Train (in-domain + OOD).

The four in-domain directories reuse the frozen domain's ``tools.py`` and
policies verbatim, but get a brand-new ``db.json`` whose entities live in
disjoint ranges.  The three train-only OOD domains ship their own tools and
policies under ``train/domains/`` and only get their DB generated here.

Usage::

    python scripts/train/build_train_dbs.py [--seed 20261129]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from _banks import (  # noqa: E402
    BANK_PREFIX,
    CITIES_TRAIN,
    ETICKET_PREFIX,
    FCOMMERCE_PREFIX,
    MFS_PREFIX,
    NAMES_TRAIN,
    RIDESHARE_PREFIX,
    TELECOM_PREFIX,
    UTILITY_PREFIX,
    dob,
    nid_last4,
    phone,
)

TRAIN = ROOT / "train"
DOMAINS = TRAIN / "domains"
FROZEN = ROOT / "domains"

IN_DOMAIN: tuple[str, ...] = ("mfs", "fcommerce", "bank", "telecom")
OOD: tuple[str, ...] = ("utility_bill", "rideshare", "eticket")


def _write_db(name: str, db: dict[str, Any]) -> Path:
    out = DOMAINS / name / "db.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(db, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return out


# Example values embedded in the frozen tools' docstrings/descriptions. They are
# not used by tool logic, so swapping them for train-range equivalents keeps the
# tool behaviour identical while removing test entities from train artefacts.
_EXAMPLE_REPLACEMENTS: dict[str, str] = {
    "01000000101": "01000000901",
    "01910000101": "01910000901",
    "T9981": "T8801",
    "TXN-9001": "TXN-9101",
    "CU001": "CU101",
    "A1001001": "A2002001",
    "CARD-4001": "CARD-4101",
    "SKU-1001": "SKU-2001",
    "C001": "C101",
    "O1001": "O2001",
    "R5001": "R5101",
    "LN-3001": "LN-3101",
    "FD-5001": "FD-5101",
    "B-7001": "B-7101",
    "TPD-5001": "TPD-6001",
}


def _copy_shared(name: str) -> None:
    """Reuse the frozen tools and policies; only example ids change."""
    for fname in ("tools.py", "policy.en.md", "policy.bn.md"):
        src = FROZEN / name / fname
        dst = DOMAINS / name / fname
        dst.parent.mkdir(parents=True, exist_ok=True)
        text = src.read_text(encoding="utf-8")
        for old, new in _EXAMPLE_REPLACEMENTS.items():
            text = text.replace(old, new)
        dst.write_text(text, encoding="utf-8")


def _name(i: int) -> str:
    return NAMES_TRAIN[i % len(NAMES_TRAIN)]


def _city(i: int) -> str:
    return CITIES_TRAIN[i % len(CITIES_TRAIN)]


def _addr(i: int) -> str:
    return f"House {3 + i}, Lane {2 + i % 7}, {_city(i)}"


def _date(day: int) -> str:
    return f"2026-11-{day:02d}"


# --------------------------------------------------------------------------- #
# In-domain DBs (same shape, disjoint values)
# --------------------------------------------------------------------------- #
def build_mfs() -> dict[str, Any]:
    accounts: list[dict[str, Any]] = []
    for i in range(16):
        accounts.append(
            {
                "phone": phone(MFS_PREFIX, i),
                "name": _name(i),
                "nid_last4": nid_last4(i),
                "dob": dob(i),
                "balance": [
                    18450,
                    6200,
                    33750,
                    990,
                    42100,
                    7500,
                    15800,
                    26000,
                    1250,
                    30500,
                    8800,
                    47200,
                    640,
                    21300,
                    11900,
                    28900,
                ][i],
                "daily_send_limit": 25000 if i % 4 else 50000,
                "sent_today": [
                    0,
                    4000,
                    24500,
                    0,
                    9000,
                    0,
                    1000,
                    0,
                    24900,
                    0,
                    3500,
                    0,
                    0,
                    18000,
                    0,
                    600,
                ][i],
                "cash_out_today": 0 if i % 3 else 12000,
                "kyc_verified": i not in (7, 12),
                "status": "dormant" if i == 12 else "active",
                "joined": f"20{19 + i % 5}-0{1 + i % 9}-1{i % 9}",
            }
        )
    txns = [
        {
            "txn_id": "T8801",
            "type": "send_money",
            "from": phone(MFS_PREFIX, 0),
            "to": phone(MFS_PREFIX, 3),
            "amount": 1500,
            "fee": 0,
            "status": "completed",
            "at": "2026-11-27T09:12:00",
            "note": "",
        },
        {
            "txn_id": "T8802",
            "type": "cash_out",
            "from": phone(MFS_PREFIX, 1),
            "to": "AGENT-COUNTER",
            "amount": 4000,
            "fee": 50,
            "status": "completed",
            "at": "2026-11-26T16:40:00",
            "note": "",
        },
        {
            "txn_id": "T8803",
            "type": "send_money",
            "from": phone(MFS_PREFIX, 2),
            "to": phone(MFS_PREFIX, 9),
            "amount": 999,
            "fee": 0,
            "status": "completed",
            "at": "2026-11-25T11:05:00",
            "note": "recipient mistyped",
        },
        {
            "txn_id": "T8804",
            "type": "add_money",
            "from": "BANK",
            "to": phone(MFS_PREFIX, 4),
            "amount": 10000,
            "fee": 0,
            "status": "completed",
            "at": "2026-11-24T08:30:00",
            "note": "",
        },
        {
            "txn_id": "T8805",
            "type": "send_money",
            "from": phone(MFS_PREFIX, 5),
            "to": phone(MFS_PREFIX, 1),
            "amount": 2500,
            "fee": 0,
            "status": "completed",
            "at": "2026-11-23T14:18:00",
            "note": "",
        },
    ]
    return {
        "meta": {
            "domain": "mfs",
            "brand": "Ruposhi Pay",
            "brand_note": "Fictional wallet used only by BanglaTau-Train.",
            "currency": "BDT",
            "phone_pattern": "01000000xxx",
            "version": "train-1.0",
            "today": "2026-11-29",
        },
        # Boundaries moved (999/1000/4999/5000) to force arithmetic drill.
        "fee_schedule": {
            "send_money_fee": 0,
            "add_money_fee": 0,
            "cash_out_daily_cap": 25000,
            "add_money_per_txn_cap": 50000,
            "cash_out_tiers": [
                {"min": 1, "max": 999, "rate_bp": 150, "min_fee": 15},
                {"min": 1000, "max": 4999, "rate_bp": 125, "min_fee": 0},
                {"min": 5000, "max": 25000, "rate_bp": 100, "min_fee": 0},
            ],
        },
        "accounts": accounts,
        "transactions": txns,
        "disputes": [],
        "pin_resets": [],
        "counters": {"txn": 8800, "dispute": 6000, "reset": 800},
    }


def build_fcommerce() -> dict[str, Any]:
    customers = [
        {
            "customer_id": f"C{101 + i}",
            "name": _name(i + 3),
            "phone": phone(FCOMMERCE_PREFIX, i),
            "district": _city(i + 2),
            "address": _addr(i + 2),
            "joined": f"20{21 + i % 4}-0{1 + i % 9}-1{i % 9}",
        }
        for i in range(12)
    ]
    product_names = [
        "Linen Panjabi",
        "Embroidered Scarf",
        "Steel Lunch Box",
        "Cotton Bedsheet",
        "Leather Wallet",
        "Bamboo Cutlery Set",
        "Wool Shawl",
        "Ceramic Mug",
        "Canvas Backpack",
        "Sandalwood Comb",
        "Rain Hoodie",
        "Prayer Mat",
    ]
    categories = [
        "fashion",
        "fashion",
        "kitchen",
        "home",
        "fashion",
        "kitchen",
        "fashion",
        "kitchen",
        "fashion",
        "innerwear",
        "fashion",
        "home",
    ]
    prices = [1290, 850, 640, 2150, 1780, 520, 3050, 410, 2240, 390, 2680, 1550]
    products = [
        {
            "sku": f"SKU-{2001 + i}",
            "name": product_names[i],
            "name_bn": f"নাম {i + 1}",
            "price": prices[i],
            "stock": [8, 14, 25, 6, 11, 30, 4, 22, 9, 18, 3, 16][i],
            "category": categories[i],
            "seller": f"{_city(i + 1)} Handicrafts",
        }
        for i in range(12)
    ]
    orders = []
    for i in range(20):
        sku = f"SKU-{2001 + i % 12}"
        qty = 1 + (i % 3)
        unit = prices[i % 12]
        subtotal = qty * unit
        fee = 0 if subtotal >= 2100 else (55 if (i % 2 == 0) else 95)
        status = ["placed", "dispatched", "delivered", "cancelled"][i % 4]
        orders.append(
            {
                "order_id": f"O{2001 + i}",
                "customer_id": f"C{101 + i % 12}",
                "items": [{"sku": sku, "qty": qty, "unit_price": unit}],
                "subtotal": subtotal,
                "delivery_fee": fee,
                "total": subtotal + fee,
                "payment_method": ["cod", "shaplapay", "card"][i % 3],
                "status": status,
                "placed_at": _date(1 + i % 20),
                "delivered_at": _date(6 + i % 20) if status == "delivered" else None,
                "tracking": f"TRK{4300 + i}" if status in {"dispatched", "delivered"} else None,
                "address": _addr(i % 12),
            }
        )
    return {
        "meta": {
            "brand": "Bashonto Bazaar",
            "brand_bn": "বসন্ত বাজার",
            "currency": "BDT",
            "today": "2026-11-29",
            "note": "Fictional storefront; disjoint from the frozen KenaBazaar data.",
        },
        "delivery": {
            "fees": {"Dhaka": 55, "Chattogram": 95, "other": 115},
            "free_threshold": 2100,
            "estimate": "3-6 working days",
        },
        "return_policy": {
            "window_days": 10,
            "non_returnable_categories": ["innerwear", "grocery", "medicine", "digital"],
            "refund_days": "6-8 working days",
            "delivery_fee_refundable": False,
        },
        "customers": customers,
        "products": products,
        "orders": orders,
        "returns": [],
        "refunds": [],
        "tickets": [],
        "counters": {"order": 3000, "return": 5100, "refund": 7100, "ticket": 4100},
    }


def build_bank() -> dict[str, Any]:
    customers = [
        {
            "customer_id": f"CU{101 + i}",
            "name": _name(i + 7),
            "phone": phone(BANK_PREFIX, i),
            "nid_last4": nid_last4(i + 20),
            "dob": dob(i + 20),
            "kyc": "full" if i not in (5, 6) else "basic",
            "segment": "retail" if i % 3 else "priority",
        }
        for i in range(12)
    ]
    accounts = [
        {
            "account_no": f"A2002{1 + i:03d}",
            "customer_id": f"CU{101 + i % 12}",
            "type": "savings" if i % 3 else "current",
            "balance": [
                184000,
                62000,
                337500,
                9900,
                421000,
                75000,
                158000,
                260000,
                12500,
                305000,
                88000,
                472000,
            ][i],
            "min_balance": 1000 if i % 4 else 5000,
            "branch": _city(i + 4),
            "status": "dormant" if i == 9 else "active",
            "opened": f"20{18 + i % 6}-0{1 + i % 9}-1{i % 9}",
            "interest_rate": 3.5 + (i % 4) * 0.25,
        }
        for i in range(12)
    ]
    cards = [
        {
            "card_no": f"CARD-{4101 + i}",
            "account_no": f"A2002{1 + i:03d}",
            "customer_id": f"CU{101 + i}",
            "status": "blocked" if i == 4 else "active",
            "daily_limit": 50000,
            "used_today": [10000, 0, 48000, 2500, 0, 12000, 500, 33000, 0, 9000, 7000, 0][i],
            "network": "VISA" if i % 2 else "MASTERCARD",
            "masked": f"************{nid_last4(i + 20)}",
        }
        for i in range(12)
    ]
    txns = [
        {
            "txn_id": "TXN-9101",
            "account_no": "A2002001",
            "type": "deposit",
            "amount": 50000,
            "fee": 0,
            "at": "2026-11-25",
            "status": "completed",
            "counterparty": "CASH-DEPOSIT",
            "note": "",
        },
        {
            "txn_id": "TXN-9102",
            "account_no": "A2002002",
            "type": "withdraw",
            "amount": 12000,
            "fee": 0,
            "at": "2026-11-24",
            "status": "completed",
            "counterparty": "ATM",
            "note": "",
        },
        {
            "txn_id": "TXN-9103",
            "account_no": "A2002003",
            "type": "transfer",
            "amount": 25000,
            "fee": 25,
            "at": "2026-11-23",
            "status": "completed",
            "counterparty": "A2002007",
            "note": "",
        },
    ]
    loans = [
        {
            "loan_id": f"LN-{3101 + i}",
            "customer_id": f"CU{101 + i}",
            "account_no": f"A2002{1 + i:03d}",
            "type": "personal" if i % 2 else "home",
            "principal": 500000 + i * 25000,
            "outstanding": 312000 + i * 15000,
            "emi": 12500 + i * 500,
            "next_due": f"2026-12-{5 + i:02d}",
            "status": "overdue" if i == 3 else "current",
            "overdue_days": 12 if i == 3 else 0,
        }
        for i in range(6)
    ]
    fds = [
        {
            "fd_id": f"FD-{5101 + i}",
            "customer_id": f"CU{101 + i}",
            "account_no": f"A2002{1 + i:03d}",
            "principal": 200000 + i * 50000,
            "rate": 6.5 + i * 0.25,
            "start": f"2026-0{1 + i}-10",
            "maturity": f"2027-0{1 + i}-10",
            "status": "active",
        }
        for i in range(4)
    ]
    return {
        "meta": {
            "brand": "Kodom Bank",
            "brand_bn": "কদম ব্যাংক",
            "currency": "BDT",
            "today": "2026-11-29",
            "note": "Fictional bank; account and customer ids disjoint from v1.0.",
        },
        "fee_schedule": {
            "transfer_same_bank_fee": 0,
            "transfer_other_bank_fee": 30,
            "sms_alert_monthly": 60,
            "card_replacement_fee": 350,
            "early_fd_penalty_pct": 1.25,
            "loan_late_fee_pct": 2.5,
            "cheque_book_leaves": [25, 50],
            "cheque_book_fee": 50,
            "fd_min_amount": 20000,
            "fd_rates": {"3": 5.75, "6": 6.25, "12": 7.25, "24": 7.75, "36": 8.25},
        },
        "customers": customers,
        "accounts": accounts,
        "cards": cards,
        "transactions": txns,
        "loans": loans,
        "fixed_deposits": fds,
        "cheque_requests": [],
        "disputes": [],
        "counters": {
            "txn": 9100,
            "loan": 3100,
            "fd": 5100,
            "card": 4100,
            "cheque": 8100,
            "dispute": 6100,
        },
    }


def build_telecom() -> dict[str, Any]:
    subscribers = [
        {
            "msisdn": phone(TELECOM_PREFIX, i),
            "name": _name(i + 11),
            "nid_last4": nid_last4(i + 40),
            "dob": dob(i + 40),
            "plan_code": f"PLN-TR-{['PRE','POST'][i % 2]}-{100 + i % 4}",
            "status": "dormant" if i == 6 else "active",
            "balance": [345, 120, 2780, 60, 900, 1560, 0, 430, 2150, 88, 740, 1320][i],
            "data_mb": [1024, 2048, 512, 3072, 1500, 700, 0, 2500, 900, 1800, 600, 4096][i],
            "minutes": [30, 100, 15, 200, 60, 45, 0, 120, 25, 80, 40, 300][i],
            "sms": [50, 100, 20, 150, 60, 30, 0, 80, 25, 45, 35, 200][i],
            "roaming_enabled": i in (2, 5, 9),
            "sim_type": "eSIM" if i % 3 == 0 else "physical",
            "activated": f"20{22 + i % 3}-0{1 + i % 9}-1{i % 9}",
        }
        for i in range(12)
    ]
    plans = [
        {
            "plan_code": "PLN-TR-PRE-100",
            "name": "Oporajito Prepaid",
            "name_bn": "অপরাজিত প্রিপেইড",
            "price": 249,
            "data_mb": 1200,
            "minutes": 40,
            "sms": 60,
            "type": "prepaid",
        },
        {
            "plan_code": "PLN-TR-PRE-101",
            "name": "Oporajito Plus",
            "name_bn": "অপরাজিত প্লাস",
            "price": 399,
            "data_mb": 3000,
            "minutes": 120,
            "sms": 100,
            "type": "prepaid",
        },
        {
            "plan_code": "PLN-TR-POST-102",
            "name": "Dhul Postpaid",
            "name_bn": "ধুল পোস্টপেইড",
            "price": 599,
            "data_mb": 6000,
            "minutes": 300,
            "sms": 200,
            "type": "postpaid",
        },
        {
            "plan_code": "PLN-TR-POST-103",
            "name": "Dhul Business",
            "name_bn": "ধুল বিজনেস",
            "price": 999,
            "data_mb": 12000,
            "minutes": 600,
            "sms": 400,
            "type": "postpaid",
        },
    ]
    packs = [
        {
            "pack_code": "PK-TR-D1",
            "name": "1 GB / 10 days",
            "price": 120,
            "data_mb": 1024,
            "minutes": 0,
            "sms": 0,
            "validity_days": 10,
            "roaming_only": False,
        },
        {
            "pack_code": "PK-TR-D5",
            "name": "5 GB / 20 days",
            "price": 480,
            "data_mb": 5120,
            "minutes": 0,
            "sms": 0,
            "validity_days": 20,
            "roaming_only": False,
        },
        {
            "pack_code": "PK-TR-C100",
            "name": "100 minutes / 15 days",
            "price": 210,
            "data_mb": 0,
            "minutes": 100,
            "sms": 0,
            "validity_days": 15,
            "roaming_only": False,
        },
        {
            "pack_code": "PK-TR-R2",
            "name": "2 GB roaming / 7 days",
            "price": 650,
            "data_mb": 2048,
            "minutes": 0,
            "sms": 0,
            "validity_days": 7,
            "roaming_only": True,
        },
        {
            "pack_code": "PK-TR-ALL",
            "name": "Combo 3 GB + 200 min",
            "price": 720,
            "data_mb": 3072,
            "minutes": 200,
            "sms": 50,
            "validity_days": 30,
            "roaming_only": False,
        },
    ]
    bills = [
        {
            "bill_id": f"B-{7101 + i}",
            "msisdn": phone(TELECOM_PREFIX, 2 + i % 8),
            "month": f"2026-{8 + i % 4:02d}",
            "amount": [799, 1099, 599, 1299, 899][i],
            "due_date": f"2026-11-{10 + i}",
            "status": "unpaid" if i % 2 == 0 else "paid",
            "paid_at": None if i % 2 == 0 else f"2026-11-{5 + i}",
            "method": None if i % 2 == 0 else "shaplapay",
        }
        for i in range(5)
    ]
    return {
        "meta": {
            "brand": "Megh Telecom",
            "brand_bn": "মেঘ টেলিকম",
            "currency": "BDT",
            "today": "2026-11-29",
            "note": "Fictional operator; msisdns and ids disjoint from v1.0.",
        },
        "fee_schedule": {
            "sim_replacement_fee": 250,
            "roaming_deposit": 6000,
            "late_fee_pct": 2.5,
            "recharge_min": 20,
            "recharge_max": 5000,
            "replacement_reasons": ["lost", "stolen", "damaged"],
            "gd_reasons": ["lost", "stolen"],
        },
        "subscribers": subscribers,
        "plans": plans,
        "packs": packs,
        "bills": bills,
        "recharges": [
            {
                "recharge_id": "R-8101",
                "msisdn": phone(TELECOM_PREFIX, 0),
                "amount": 200,
                "method": "shaplapay",
                "at": "2026-11-20",
            }
        ],
        "tickets": [
            {
                "ticket_id": "T-9101",
                "msisdn": phone(TELECOM_PREFIX, 4),
                "subject": "data not refreshing",
                "status": "open",
                "opened_at": "2026-11-26",
            }
        ],
        "replacements": [],
        "counters": {"recharge": 8100, "ticket": 9100, "replacement": 5100},
    }


# --------------------------------------------------------------------------- #
# Train-only OOD DBs
# --------------------------------------------------------------------------- #
def build_utility_bill() -> dict[str, Any]:
    customers = [
        {
            "customer_id": f"UB{201 + i}",
            "name": _name(i + 2),
            "phone": phone(UTILITY_PREFIX, i, block=1),
            "nid_last4": nid_last4(i + 60),
            "dob": dob(i + 60),
            "connection_id": f"CON-{6201 + i}",
            "address": _addr(i + 5),
            "kyc_verified": i != 8,
            "status": "active" if i != 9 else "disconnected",
        }
        for i in range(12)
    ]
    bills = [
        {
            "bill_id": f"EB-{7301 + i}",
            "customer_id": f"UB{201 + i % 12}",
            "month": f"2026-{9 + i % 3:02d}",
            "units": 90 + i * 17,
            "amount": [1240, 2310, 890, 3150, 1780, 2600, 990, 1420, 2870, 620, 1990, 3450][i],
            "due_date": f"2026-11-{8 + i % 18}",
            "status": "unpaid" if i % 3 else "paid",
            "paid_at": None if i % 3 else f"2026-11-{2 + i}",
        }
        for i in range(12)
    ]
    return {
        "meta": {
            "brand": "Padma Grid",
            "brand_bn": "পদ্মা গ্রিড",
            "currency": "BDT",
            "today": "2026-11-29",
            "note": "Fictional utility provider; OOD training domain.",
        },
        "fee_schedule": {
            "late_fee_pct": 1.5,
            "reconnect_fee": 350,
            "payment_min": 100,
            "payment_max": 20000,
            "reconnect_window_days": 3,
        },
        "customers": customers,
        "bills": bills,
        "tickets": [],
        "counters": {"ticket": 5200, "reconnect": 8200},
    }


def build_rideshare() -> dict[str, Any]:
    riders = [
        {
            "rider_id": f"RD{301 + i}",
            "name": _name(i + 9),
            "phone": phone(RIDESHARE_PREFIX, i, block=1),
            "nid_last4": nid_last4(i + 70),
            "dob": dob(i + 70),
            "kyc_verified": i != 7,
            "wallet_balance": [1200, 350, 2800, 90, 1900, 640, 3300, 0, 1500, 780, 4100, 220][i],
        }
        for i in range(12)
    ]
    trips = [
        {
            "trip_id": f"TR-{8401 + i}",
            "rider_id": f"RD{301 + i % 12}",
            "from": _city(i),
            "to": _city(i + 3),
            "fare": [180, 320, 95, 640, 210, 410, 150, 275, 520, 130, 390, 240][i],
            "status": ["completed", "accepted", "dispatched", "cancelled"][i % 4],
            "driver_ref": f"DRV-{9100 + i}",
            "requested_at": f"2026-11-{24 + i % 6:02d}T09:00:00",
            "cancelled_at": None,
        }
        for i in range(12)
    ]
    return {
        "meta": {
            "brand": "Chaka Ride",
            "brand_bn": "চাকা রাইড",
            "currency": "BDT",
            "today": "2026-11-29",
            "note": "Fictional ride-share service; OOD training domain.",
        },
        "fee_schedule": {
            "cancel_free_minutes": 3,
            "refund_window_days": 5,
            "support_fee": 40,
            "max_refund": 5000,
        },
        "riders": riders,
        "trips": trips,
        "refunds": [],
        "tickets": [],
        "counters": {"refund": 9300, "ticket": 8300},
    }


def build_eticket() -> dict[str, Any]:
    passengers = [
        {
            "passenger_id": f"PS{401 + i}",
            "name": _name(i + 13),
            "phone": phone(ETICKET_PREFIX, i, block=1),
            "nid_last4": nid_last4(i + 80),
            "dob": dob(i + 80),
            "kyc_verified": i != 6,
        }
        for i in range(12)
    ]
    journeys = [
        {
            "journey_id": f"JY-{5101 + i}",
            "operator": "Bornali Paribahan",
            "origin": _city(i),
            "destination": _city(i + 5),
            "departure": f"2026-12-{1 + i:02d}T0{6 + i % 3}:00:00",
            "base_fare": [450, 720, 310, 980, 560, 810, 390, 640, 1120, 480, 730, 590][i],
            "seats_left": 3 + i,
        }
        for i in range(12)
    ]
    bookings = [
        {
            "booking_id": f"BK-{9401 + i}",
            "passenger_id": f"PS{401 + i % 12}",
            "journey_id": f"JY-{5101 + i % 12}",
            "seat": f"{1 + i % 8}{chr(65 + i % 4)}",
            "fare": [450, 720, 310, 980, 560, 810, 390, 640, 1120, 480, 730, 590][i],
            "status": "confirmed" if i % 4 else "cancelled",
            "booked_at": f"2026-11-{5 + i:02d}",
            "cancelled_at": None,
        }
        for i in range(12)
    ]
    return {
        "meta": {
            "brand": "Bornali Ticketing",
            "brand_bn": "বর্ণালী টিকেটিং",
            "currency": "BDT",
            "today": "2026-11-29",
            "note": "Fictional bus/train ticketing; OOD training domain.",
        },
        "fee_schedule": {
            "cancel_fee_pct": 10.0,
            "reschedule_fee": 150,
            "cancel_cutoff_hours": 24,
            "refund_days": "7-10 working days",
        },
        "passengers": passengers,
        "journeys": journeys,
        "bookings": bookings,
        "refunds": [],
        "tickets": [],
        "counters": {"refund": 9500, "ticket": 7500},
    }


BUILDERS = {
    "mfs": build_mfs,
    "fcommerce": build_fcommerce,
    "bank": build_bank,
    "telecom": build_telecom,
    "utility_bill": build_utility_bill,
    "rideshare": build_rideshare,
    "eticket": build_eticket,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--seed",
        type=int,
        default=20261129,
        help="seed for reproducible DB generation (default: 20261129)",
    )
    args = parser.parse_args()
    # The builders use fixed offsets rather than RNG, but keep the seed in the
    # metadata so a different seed is still observable/reproducible.
    for name in IN_DOMAIN + OOD:
        db = BUILDERS[name]()
        db["meta"]["train_seed"] = args.seed
        path = _write_db(name, db)
        print(f"[build] {name}: {path}")
        if name in IN_DOMAIN:
            _copy_shared(name)


if __name__ == "__main__":
    main()
