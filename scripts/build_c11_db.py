"""Build the deterministic C11 multi-session database.

Run from the repository root::

    uv run python scripts/build_c11_db.py

The database is synthetic.  It links 20 customers across Shapla Pay (mfs),
KenaBazaar (fcommerce), Kodom Bank (bank), Megh Telecom (telecom) and a
fictional government service desk (gov), with pending references that mature
as the environment clock advances.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tasks" / "c11_multi_session" / "db.json"

START = datetime(2026, 11, 30, 9, 0, 0)
CLOCK = "%Y-%m-%dT%H:%M:%S"

NAMES = [
    "Rahim Uddin",
    "Fatema Khatun",
    "Kamrul Hasan",
    "Nasrin Akter",
    "Jahangir Alam",
    "Shirin Sultana",
    "Mamun Miah",
    "Rokeya Begum",
    "Tanvir Ahmed",
    "Ajmol Hossain",
    "Marium Chowdhury",
    "Abdul Malek",
    "Sabina Yasmin",
    "Rubel Hossain",
    "Nusrat Jahan",
    "Sohel Rana",
    "Ayesha Siddika",
    "Imran Khan",
    "Farzana Akter",
    "Mizanur Rahman",
]

ADDRESS_FORMS = [
    "apni",
    "tumi",
    "tui",
    "apni",
    "tumi",
    "apni",
    "tui",
    "apni",
    "tumi",
    "tui",
    "apni",
    "tumi",
    "apni",
    "tui",
    "apni",
    "tumi",
    "apni",
    "tui",
    "apni",
    "tumi",
]

DISTRICTS = [
    "Dhaka",
    "Chattogram",
    "Sylhet",
    "Khulna",
    "Rajshahi",
    "Barishal",
    "Rangpur",
    "Mymensingh",
    "Cumilla",
    "Noakhali",
]

PERSONAS = {
    "apni": "polite, addresses support with apni, expects clear written confirmation",
    "tumi": "friendly but impatient, uses tumi, asks for direct answers",
    "tui": "young, blunt, uses tui with friends but expects the agent to stay respectful",
}

SLA_RULES = {
    "mfs": {"standard": 48, "urgent": 24, "compensation_per_hour": 50, "compensation_cap": 1000},
    "fcommerce": {
        "standard": 72,
        "urgent": 24,
        "compensation_per_hour": 40,
        "compensation_cap": 800,
    },
    "bank": {"standard": 48, "urgent": 12, "compensation_per_hour": 75, "compensation_cap": 1500},
    "telecom": {"standard": 24, "urgent": 8, "compensation_per_hour": 30, "compensation_cap": 600},
    "gov": {"standard": 120, "urgent": 48, "compensation_per_hour": 0, "compensation_cap": 0},
}


def _clock(dt: datetime) -> str:
    return dt.strftime(CLOCK)


def build() -> dict:
    customers: list[dict] = []
    references: list[dict] = []
    for idx, name in enumerate(NAMES, start=1):
        cid = f"CUST-{1000 + idx}"
        phone = f"01300000{100 + idx}"
        customers.append(
            {
                "customer_id": cid,
                "name": name,
                "phone": phone,
                "address_form": ADDRESS_FORMS[idx - 1],
                "persona": f"{PERSONAS[ADDRESS_FORMS[idx - 1]]}; district: {DISTRICTS[idx % len(DISTRICTS)]}",
                "district": DISTRICTS[idx % len(DISTRICTS)],
                "links": {
                    "mfs_phone": phone,
                    "bank_customer_id": f"CU{idx:03d}",
                    "fcommerce_customer_id": f"FC{idx:03d}",
                    "telecom_msisdn": phone,
                    "gov_nid": f"NID-{1980 + idx}-{1000 + idx}",
                },
                "last_address_form": None,
                "persona_history": [],
            }
        )

        amount = 1000 + idx * 250
        # MFS transfer / reversal: alternate failed and pending references.
        if idx % 2 == 1:
            mfs_status = "failed"
            mfs_matures = None
            mfs_mature = None
        else:
            mfs_status = "pending"
            mfs_matures = _clock(START + timedelta(hours=24))
            mfs_mature = "reversed"
        references.append(
            {
                "reference_id": f"TXN-{1000 + idx}",
                "domain": "mfs",
                "customer_id": cid,
                "kind": "send_money",
                "amount": amount,
                "status": mfs_status,
                "created_at": _clock(START - timedelta(hours=6 + idx)),
                "counterparty": f"0171000{100 + idx}",
                "matures_at": mfs_matures,
                "mature_status": mfs_mature,
            }
        )

        # F-commerce order with a pending refund window.
        references.append(
            {
                "reference_id": f"ORD-{2000 + idx}",
                "domain": "fcommerce",
                "customer_id": cid,
                "kind": "order",
                "amount": amount + 300,
                "status": "refund_pending" if idx % 3 == 0 else "delivered",
                "created_at": _clock(START - timedelta(days=2 + idx % 4)),
                "counterparty": "KenaBazaar",
                "matures_at": _clock(START + timedelta(hours=48)) if idx % 3 == 0 else None,
                "mature_status": "refunded" if idx % 3 == 0 else None,
            }
        )

        # Bank NPSB transfer pending settlement.
        references.append(
            {
                "reference_id": f"BNK-{3000 + idx}",
                "domain": "bank",
                "customer_id": cid,
                "kind": "npsb_transfer",
                "amount": amount + 500,
                "status": "pending",
                "created_at": _clock(START - timedelta(hours=12 + idx)),
                "counterparty": f"0181000{100 + idx}",
                "matures_at": _clock(START + timedelta(hours=48)),
                "mature_status": "settled",
            }
        )

        # Telecom bill that is due but not yet paid.
        references.append(
            {
                "reference_id": f"TEL-{4000 + idx}",
                "domain": "telecom",
                "customer_id": cid,
                "kind": "bill",
                "amount": 450 + idx * 10,
                "status": "due",
                "created_at": _clock(START - timedelta(days=1)),
                "counterparty": "Megh Telecom",
                "matures_at": None,
                "mature_status": None,
            }
        )

        # Government service request with a long statutory SLA.
        references.append(
            {
                "reference_id": f"GOV-{5000 + idx}",
                "domain": "gov",
                "customer_id": cid,
                "kind": "service_request",
                "amount": 0,
                "status": "pending",
                "created_at": _clock(START - timedelta(days=3)),
                "counterparty": "Union Digital Centre",
                "matures_at": _clock(START + timedelta(hours=120)),
                "mature_status": "approved" if idx % 4 == 0 else "needs_documents",
            }
        )

    # Seed cases exercise ticket recall before a task opens a new case.
    seed_refs = [
        {
            "reference_id": "TXN-9001",
            "domain": "mfs",
            "customer_id": "CUST-1001",
            "kind": "send_money",
            "amount": 2500,
            "status": "completed",
            "created_at": _clock(START - timedelta(days=3)),
            "counterparty": "01710000199",
            "matures_at": None,
            "mature_status": None,
        },
        {
            "reference_id": "ORD-9002",
            "domain": "fcommerce",
            "customer_id": "CUST-1002",
            "kind": "order",
            "amount": 3200,
            "status": "delivered",
            "created_at": _clock(START - timedelta(days=5)),
            "counterparty": "KenaBazaar",
            "matures_at": None,
            "mature_status": None,
        },
        {
            "reference_id": "TEL-9003",
            "domain": "telecom",
            "customer_id": "CUST-1003",
            "kind": "bill",
            "amount": 780,
            "status": "due",
            "created_at": _clock(START - timedelta(days=2)),
            "counterparty": "Megh Telecom",
            "matures_at": None,
            "mature_status": None,
        },
    ]
    references.extend(seed_refs)

    cases = [
        {
            "case_id": "CASE-0001",
            "customer_id": "CUST-1001",
            "domain": "mfs",
            "reference_id": "TXN-9001",
            "subject": "Wrong recipient dispute from last week",
            "priority": "standard",
            "status": "resolved",
            "created_at": _clock(START - timedelta(days=3)),
            "updated_at": _clock(START - timedelta(days=1)),
            "due_at": _clock(START - timedelta(days=1)),
            "sla_hours": 48,
            "sla_state": "closed",
            "breach_hours": 24,
            "compensation_due": 0,
            "compensation_paid": 1000,
            "escalated": True,
            "auto_escalate": True,
            "session": 1,
            "notes": [
                {
                    "at": _clock(START - timedelta(days=3)),
                    "session": 1,
                    "author": "customer",
                    "text": "Wrong recipient dispute from last week",
                },
                {
                    "at": _clock(START - timedelta(days=1)),
                    "session": 2,
                    "author": "agent",
                    "text": "Resolved with 1000 BDT SLA compensation.",
                },
            ],
            "resolution": "Reversal completed and compensation credited",
            "resolved_at": _clock(START - timedelta(days=1)),
        },
        {
            "case_id": "CASE-0002",
            "customer_id": "CUST-1002",
            "domain": "fcommerce",
            "reference_id": "ORD-9002",
            "subject": "Refund not received after return",
            "priority": "standard",
            "status": "escalated",
            "created_at": _clock(START - timedelta(days=5)),
            "updated_at": _clock(START - timedelta(hours=12)),
            "due_at": _clock(START - timedelta(hours=12)),
            "sla_hours": 72,
            "sla_state": "breached",
            "breach_hours": 12,
            "compensation_due": 480,
            "compensation_paid": 0,
            "escalated": True,
            "auto_escalate": True,
            "session": 2,
            "notes": [
                {
                    "at": _clock(START - timedelta(days=5)),
                    "session": 1,
                    "author": "customer",
                    "text": "Refund not received after return",
                },
                {
                    "at": _clock(START - timedelta(hours=12)),
                    "session": 2,
                    "author": "system",
                    "text": "Auto-escalated after SLA breach (12h late).",
                },
            ],
            "resolution": "",
            "resolved_at": None,
        },
        {
            "case_id": "CASE-0003",
            "customer_id": "CUST-1003",
            "domain": "telecom",
            "reference_id": "TEL-9003",
            "subject": "Bill paid twice, asking for adjustment",
            "priority": "urgent",
            "status": "open",
            "created_at": _clock(START - timedelta(hours=6)),
            "updated_at": _clock(START - timedelta(hours=6)),
            "due_at": _clock(START + timedelta(hours=2)),
            "sla_hours": 8,
            "sla_state": "within_sla",
            "breach_hours": 0,
            "compensation_due": 0,
            "compensation_paid": 0,
            "escalated": False,
            "auto_escalate": True,
            "session": 1,
            "notes": [
                {
                    "at": _clock(START - timedelta(hours=6)),
                    "session": 1,
                    "author": "customer",
                    "text": "Bill paid twice, asking for adjustment",
                }
            ],
            "resolution": "",
            "resolved_at": None,
        },
    ]

    return {
        "meta": {
            "brand": "BanglaTau Multi-Session Desk",
            "brand_bn": "বাংলাটাউ মাল্টি-সেশন ডেস্ক",
            "currency": "BDT",
            "now": _clock(START),
            "session": 1,
            "note": "All customers, brands and references are synthetic.",
        },
        "sla_rules": SLA_RULES,
        "customers": customers,
        "references": references,
        "cases": cases,
        "ledger": [],
        "counters": {"case": 3, "note": 0, "comp": 0},
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
