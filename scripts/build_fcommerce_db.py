"""Build ``domains/fcommerce/db.json`` (KenaBazaar).

The database is generated, not hand-edited, so order totals are always
consistent with the delivery-fee policy.  All people, phone numbers and orders
are synthetic.

Run:  python scripts/build_fcommerce_db.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "domains" / "fcommerce" / "db.json"

DELIVERY_FEES = {"Dhaka": 60, "Chattogram": 100}
DEFAULT_FEE = 120
FREE_THRESHOLD = 2000

CUSTOMERS = [
    {
        "customer_id": "C001",
        "name": "Rahim Uddin",
        "phone": "01710000101",
        "district": "Dhaka",
        "address": "House 12, Road 4, Mirpur 10, Dhaka",
        "joined": "2023-02-11",
    },
    {
        "customer_id": "C002",
        "name": "Fatema Khatun",
        "phone": "01710000102",
        "district": "Chattogram",
        "address": "Flat 3B, Agrabad C/A, Chattogram",
        "joined": "2022-09-30",
    },
    {
        "customer_id": "C003",
        "name": "Kamrul Hasan",
        "phone": "01710000103",
        "district": "Bogura",
        "address": "Station Road, Sutrapur, Bogura",
        "joined": "2024-01-19",
    },
    {
        "customer_id": "C004",
        "name": "Nasrin Akter",
        "phone": "01710000104",
        "district": "Sylhet",
        "address": "Zindabazar, Sylhet Sadar",
        "joined": "2023-07-05",
    },
    {
        "customer_id": "C005",
        "name": "Jahangir Alam",
        "phone": "01710000105",
        "district": "Khulna",
        "address": "Sonadanga R/A, Khulna",
        "joined": "2021-11-23",
    },
    {
        "customer_id": "C006",
        "name": "Shirin Sultana",
        "phone": "01710000106",
        "district": "Dhaka",
        "address": "House 7, Uttara Sector 11, Dhaka",
        "joined": "2022-04-14",
    },
    {
        "customer_id": "C007",
        "name": "Mamun Miah",
        "phone": "01710000107",
        "district": "Cumilla",
        "address": "Kandirpar, Cumilla",
        "joined": "2023-12-02",
    },
    {
        "customer_id": "C008",
        "name": "Rokeya Begum",
        "phone": "01710000108",
        "district": "Rangpur",
        "address": "Dhap Bazar, Rangpur",
        "joined": "2020-06-18",
    },
    {
        "customer_id": "C009",
        "name": "Tanvir Ahmed",
        "phone": "01710000109",
        "district": "Jashore",
        "address": "Chanchra More, Jashore",
        "joined": "2024-03-27",
    },
    {
        "customer_id": "C010",
        "name": "Marium Chowdhury",
        "phone": "01710000110",
        "district": "Dhaka",
        "address": "House 22, Dhanmondi 9/A, Dhaka",
        "joined": "2021-08-08",
    },
]

PRODUCTS = [
    ("SKU-1001", "Cotton Panjabi", "সুতি পাঞ্জাবি", 1450, 12, "fashion", "Dhaka Fashion House"),
    ("SKU-1002", "Printed Saree", "প্রিন্টেড শাড়ি", 2200, 8, "fashion", "Jamdani Corner"),
    ("SKU-1003", "Kids T-shirt", "শিশুদের টি-শার্ট", 450, 30, "fashion", "Little Star"),
    ("SKU-1004", "Sports Sneakers", "স্পোর্টস স্নিকার", 3200, 5, "footwear", "Step Up BD"),
    ("SKU-1005", "Leather Sandal", "চামড়ার স্যান্ডেল", 1800, 0, "footwear", "Step Up BD"),
    ("SKU-1006", "Steel Water Bottle", "স্টিলের পানির বোতল", 650, 40, "home", "Home Essentials"),
    ("SKU-1007", "Non-stick Frying Pan", "নন-স্টিক ফ্রাইং প্যান", 1250, 15, "home", "Home Essentials"),
    ("SKU-1008", "Cotton Innerwear", "সুতি ইনারওয়্যার", 300, 50, "innerwear", "Comfort Line"),
    ("SKU-1009", "Organic Honey 500g", "অর্গানিক মধু ৫০০ গ্রাম", 900, 20, "grocery", "Sundarban Foods"),
    ("SKU-1010", "Digital Quran Pen", "ডিজিটাল কুরআন পেন", 2500, 7, "digital", "Deen Store"),
    ("SKU-1011", "Office Backpack", "অফিস ব্যাকপ্যাক", 1650, 18, "accessories", "Urban Carry"),
    ("SKU-1012", "Bed Sheet Set", "বেড শিট সেট", 1900, 9, "home", "Home Essentials"),
]

# order id, customer, status, [(sku, qty)], payment, placed_at, delivered_at,
# tracking, address
ORDERS = [
    (
        "O1001",
        "C001",
        "delivered",
        [("SKU-1001", 1)],
        "shaplapay",
        "2026-11-21",
        "2026-11-24",
        "HBX-DHK-1001",
        "House 12, Road 4, Mirpur 10, Dhaka",
    ),
    (
        "O1002",
        "C002",
        "delivered",
        [("SKU-1002", 1)],
        "cod",
        "2026-11-12",
        "2026-11-15",
        "HBX-CTG-1002",
        "Flat 3B, Agrabad C/A, Chattogram",
    ),
    (
        "O1003",
        "C003",
        "shipped",
        [("SKU-1004", 1)],
        "card",
        "2026-11-25",
        None,
        "HBX-BOG-1003",
        "Station Road, Sutrapur, Bogura",
    ),
    (
        "O1004",
        "C004",
        "placed",
        [("SKU-1006", 2)],
        "cod",
        "2026-11-28",
        None,
        None,
        "Zindabazar, Sylhet Sadar",
    ),
    (
        "O1005",
        "C005",
        "placed",
        [("SKU-1003", 3)],
        "shaplapay",
        "2026-11-28",
        None,
        None,
        "Sonadanga R/A, Khulna",
    ),
    (
        "O1006",
        "C006",
        "delivered",
        [("SKU-1008", 2)],
        "cod",
        "2026-11-22",
        "2026-11-25",
        "HBX-DHK-1006",
        "House 7, Uttara Sector 11, Dhaka",
    ),
    (
        "O1007",
        "C007",
        "delivered",
        [("SKU-1009", 1)],
        "cod",
        "2026-11-19",
        "2026-11-22",
        "HBX-CUM-1007",
        "Kandirpar, Cumilla",
    ),
    (
        "O1008",
        "C008",
        "delivered",
        [("SKU-1007", 1)],
        "card",
        "2026-11-17",
        "2026-11-20",
        "HBX-RNG-1008",
        "Dhap Bazar, Rangpur",
    ),
    (
        "O1009",
        "C009",
        "delivered",
        [("SKU-1011", 1)],
        "shaplapay",
        "2026-11-23",
        "2026-11-26",
        "HBX-JAS-1009",
        "Chanchra More, Jashore",
    ),
    (
        "O1010",
        "C010",
        "delivered",
        [("SKU-1012", 1)],
        "cod",
        "2026-11-20",
        "2026-11-23",
        "HBX-DHK-1010",
        "House 22, Dhanmondi 9/A, Dhaka",
    ),
    (
        "O1011",
        "C001",
        "delivered",
        [("SKU-1010", 1)],
        "card",
        "2026-11-07",
        "2026-11-10",
        "HBX-DHK-1011",
        "House 12, Road 4, Mirpur 10, Dhaka",
    ),
    (
        "O1012",
        "C002",
        "cancelled",
        [("SKU-1003", 1)],
        "shaplapay",
        "2026-11-18",
        None,
        None,
        "Flat 3B, Agrabad C/A, Chattogram",
    ),
    (
        "O1013",
        "C003",
        "delivered",
        [("SKU-1002", 1)],
        "cod",
        "2026-11-24",
        "2026-11-27",
        "HBX-BOG-1013",
        "Station Road, Sutrapur, Bogura",
    ),
    (
        "O1014",
        "C006",
        "delivered",
        [("SKU-1001", 2)],
        "card",
        "2026-11-16",
        "2026-11-19",
        "HBX-DHK-1014",
        "House 7, Uttara Sector 11, Dhaka",
    ),
    (
        "O1015",
        "C004",
        "shipped",
        [("SKU-1007", 1)],
        "cod",
        "2026-11-26",
        None,
        "HBX-SYL-1015",
        "Zindabazar, Sylhet Sadar",
    ),
    (
        "O1016",
        "C005",
        "placed",
        [("SKU-1012", 1)],
        "cod",
        "2026-11-28",
        None,
        None,
        "Sonadanga R/A, Khulna",
    ),
    (
        "O1017",
        "C007",
        "delivered",
        [("SKU-1006", 1)],
        "cod",
        "2026-11-18",
        "2026-11-21",
        "HBX-CUM-1017",
        "Kandirpar, Cumilla",
    ),
    (
        "O1018",
        "C008",
        "delivered",
        [("SKU-1004", 1)],
        "card",
        "2026-11-21",
        "2026-11-24",
        "HBX-RNG-1018",
        "Dhap Bazar, Rangpur",
    ),
    (
        "O1019",
        "C009",
        "placed",
        [("SKU-1001", 1)],
        "shaplapay",
        "2026-11-28",
        None,
        None,
        "Chanchra More, Jashore",
    ),
    (
        "O1020",
        "C010",
        "delivered",
        [("SKU-1009", 1)],
        "cod",
        "2026-11-24",
        "2026-11-27",
        "HBX-DHK-1020",
        "House 22, Dhanmondi 9/A, Dhaka",
    ),
]


def delivery_fee(district: str, subtotal: int) -> int:
    if subtotal >= FREE_THRESHOLD:
        return 0
    return DELIVERY_FEES.get(district, DEFAULT_FEE)


def main() -> None:
    products = [
        {
            "sku": sku,
            "name": name,
            "name_bn": name_bn,
            "price": price,
            "stock": stock,
            "category": category,
            "seller": seller,
        }
        for sku, name, name_bn, price, stock, category, seller in PRODUCTS
    ]
    price_of = {p["sku"]: p["price"] for p in products}
    customers = {c["customer_id"]: c for c in CUSTOMERS}

    orders = []
    for oid, cid, status, items, payment, placed, delivered, tracking, address in ORDERS:
        lines = [{"sku": sku, "qty": qty, "unit_price": price_of[sku]} for sku, qty in items]
        subtotal = sum(line["qty"] * line["unit_price"] for line in lines)
        fee = delivery_fee(customers[cid]["district"], subtotal)
        orders.append(
            {
                "order_id": oid,
                "customer_id": cid,
                "items": lines,
                "subtotal": subtotal,
                "delivery_fee": fee,
                "total": subtotal + fee,
                "payment_method": payment,
                "status": status,
                "placed_at": placed,
                "delivered_at": delivered,
                "tracking": tracking,
                "address": address,
            }
        )

    db = {
        "meta": {
            "brand": "KenaBazaar",
            "brand_bn": "হাটবাজার",
            "currency": "BDT",
            "today": "2026-11-28",
            "note": "All customers, products and orders are synthetic.",
        },
        "delivery": {
            "fees": {"Dhaka": 60, "Chattogram": 100, "other": 120},
            "free_threshold": FREE_THRESHOLD,
            "estimate": "2-5 working days",
        },
        "return_policy": {
            "window_days": 7,
            "non_returnable_categories": ["innerwear", "grocery", "medicine", "digital"],
            "refund_days": "5-7 working days",
            "delivery_fee_refundable": False,
        },
        "customers": CUSTOMERS,
        "products": products,
        "orders": orders,
        "returns": [
            {
                "return_id": "R5001",
                "order_id": "O1018",
                "customer_id": "C008",
                "sku": "SKU-1004",
                "qty": 1,
                "reason": "size does not fit",
                "status": "requested",
                "requested_at": "2026-11-27",
                "refund_estimate": 3200,
            }
        ],
        "refunds": [
            {
                "refund_id": "RF7001",
                "order_id": "O1012",
                "customer_id": "C002",
                "amount": 550,
                "method": "shaplapay",
                "status": "completed",
                "created_at": "2026-11-19",
                "eta": "5-7 working days",
            }
        ],
        "tickets": [
            {
                "ticket_id": "TK3001",
                "customer_id": "C002",
                "order_id": "O1002",
                "subject": "delivery delayed",
                "status": "closed",
                "opened_at": "2026-11-14",
            },
            {
                "ticket_id": "TK3002",
                "customer_id": "C006",
                "order_id": "O1006",
                "subject": "wrong item received",
                "status": "open",
                "opened_at": "2026-11-26",
            },
        ],
        "counters": {"order": 2000, "return": 5001, "refund": 7001, "ticket": 3002},
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(orders)} orders, {len(products)} products)")


if __name__ == "__main__":
    main()
