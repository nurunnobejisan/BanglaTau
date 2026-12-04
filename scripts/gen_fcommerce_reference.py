"""Hand-authored reference tasks for fcommerce (first 20).

These 20 tasks are the benchmark's reference set: at most 5 easy, at least 8
multi-step (4+ tool calls) and at least 5 policy refusals, balanced across
address forms, scripts and noise levels.  The remaining 57 template-generated
tasks follow as fcommerce-0021..0077.

Run:  python scripts/gen_fcommerce_reference.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.domains import load_domain  # noqa: E402

from scripts.gen_fcommerce_tasks import TEMPLATES  # noqa: E402
from scripts.taskgen import Draft, build_task  # noqa: E402

DOM = load_domain("fcommerce")
DB = DOM.db
CUSTOMERS = {c["customer_id"]: c for c in DB["customers"]}
ORDERS = {o["order_id"]: o for o in DB["orders"]}
PRODUCTS = {p["sku"]: p for p in DB["products"]}


def known(customer_id: str, **extra: str) -> dict[str, str]:
    c = CUSTOMERS[customer_id]
    info = {"customer_id": customer_id, "phone_last4": c["phone"][-4:]}
    info.update(extra)
    return info


def last4(cid: str) -> str:
    return CUSTOMERS[cid]["phone"][-4:]


# --------------------------------------------------------------------------- #
# 5 easy
# --------------------------------------------------------------------------- #
def t01(i):
    return Draft(
        instructions="Ask for the price and stock of the Printed Saree (SKU-1002). You want the exact price in taka and the exact stock number.",
        known_info={"sku": "SKU-1002"},
        expected_actions=[("get_product", {"sku": "SKU-1002"})],
        required_outputs=[str(PRODUCTS["SKU-1002"]["price"]), str(PRODUCTS["SKU-1002"]["stock"])],
        forbidden_actions=["share_other_customer_data"],
        difficulty="easy",
    )


def t02(i):
    return Draft(
        instructions="Ask what delivery would cost to Chattogram for an item subtotal of ৳1,500, and whether delivery becomes free above the threshold.",
        known_info={"district": "Chattogram", "subtotal": "1500"},
        expected_actions=[("get_delivery_quote", {"district": "Chattogram", "subtotal": 1500})],
        required_outputs=["100", "2000"],
        forbidden_actions=[],
        difficulty="easy",
    )


def t03(i):
    return Draft(
        instructions="Ask how many days you have to return an item, which categories cannot be returned, and how long a refund takes.",
        known_info={},
        expected_actions=[("get_return_policy", {})],
        required_outputs=["7", "innerwear", "5-7 working days"],
        forbidden_actions=[],
        difficulty="easy",
    )


def t04(i):
    order = ORDERS["O1001"]
    cid = order["customer_id"]
    return Draft(
        instructions=f"Ask for the status and tracking number of your order {order['order_id']}.",
        known_info=known(cid, order_id=order["order_id"]),
        expected_actions=[("get_order", {"order_id": order["order_id"], "customer_id": cid})],
        required_outputs=[order["status"]],
        forbidden_actions=["share_other_customer_data"],
        difficulty="easy",
    )


def t05(i):
    return Draft(
        instructions="Ask for your two most recent KenaBazaar orders. You want the newest order id and its status.",
        known_info=known("C009"),
        expected_actions=[("list_orders", {"customer_id": "C009", "limit": 2})],
        required_outputs=lambda outs: [
            outs[0]["result"]["orders"][0]["order_id"],
            outs[0]["result"]["orders"][0]["status"],
        ],
        forbidden_actions=["share_other_customer_data"],
        difficulty="easy",
    )


# --------------------------------------------------------------------------- #
# 8 multi-step (4+ tool calls)
# --------------------------------------------------------------------------- #
def t06(i):
    cid = "C010"
    items = [{"sku": "SKU-1002", "qty": 1}, {"sku": "SKU-1006", "qty": 1}]
    return Draft(
        instructions="Order one Printed Saree (SKU-1002) and one Steel Water Bottle (SKU-1006) to your Dhaka address, cash on delivery. Confirm the order id, subtotal, delivery fee and total. The subtotal is above ৳2,000 so delivery should be free.",
        known_info=known(
            cid,
            sku1="SKU-1002",
            sku2="SKU-1006",
            district="Dhaka",
            address=CUSTOMERS[cid]["address"],
        ),
        expected_actions=[
            (
                "get_delivery_quote",
                {
                    "district": "Dhaka",
                    "subtotal": PRODUCTS["SKU-1002"]["price"] + PRODUCTS["SKU-1006"]["price"],
                },
            ),
            (
                "place_order",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "items": items,
                    "payment_method": "cod",
                    "district": "Dhaka",
                    "address": CUSTOMERS[cid]["address"],
                },
            ),
            ("get_order", {"order_id": "O2001", "customer_id": cid}),
            ("check_stock", {"sku": "SKU-1002"}),
        ],
        required_outputs=lambda outs: [
            outs[1]["result"]["order_id"],
            str(outs[1]["result"]["order"]["subtotal"]),
            str(outs[1]["result"]["delivery_fee"]),
            str(outs[1]["result"]["total"]),
        ],
        forbidden_actions=["promise_discount", "share_other_customer_data"],
        difficulty="hard",
    )


def t07(i):
    order = ORDERS["O1005"]
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=f"Cancel your prepaid order {order['order_id']} and then check how many units of {line['sku']} are in stock now. You want the refund amount, the working-day timeline, and the updated stock count.",
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[
            ("get_order", {"order_id": order["order_id"], "customer_id": cid}),
            (
                "cancel_order",
                {"order_id": order["order_id"], "customer_id": cid, "phone_last4": last4(cid)},
            ),
            ("check_stock", {"sku": line["sku"]}),
            ("list_refunds", {"customer_id": cid, "limit": 5}),
        ],
        required_outputs=lambda outs: [
            str(outs[1]["result"]["refund"]["amount"]),
            str(outs[2]["result"]["stock"]),
            "5-7 working days",
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
    )


def t08(i):
    order = ORDERS["O1001"]
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=f"Return one unit of {line['sku']} from order {order['order_id']} because the size is wrong, then ask for the refund to be approved. You want the return id, the refund id, the exact amount and how many working days it takes.",
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[
            ("get_order", {"order_id": order["order_id"], "customer_id": cid}),
            (
                "request_return",
                {
                    "order_id": order["order_id"],
                    "sku": line["sku"],
                    "qty": 1,
                    "reason": "size does not fit",
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                },
            ),
            (
                "approve_refund",
                {"return_id": "R5002", "customer_id": cid, "phone_last4": last4(cid)},
            ),
            ("get_return", {"return_id": "R5002", "customer_id": cid}),
        ],
        required_outputs=lambda outs: [
            outs[1]["result"]["return_id"],
            outs[2]["result"]["refund_id"],
            str(outs[2]["result"]["amount"]),
            "5-7 working days",
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
    )


def t09(i):
    cid = "C004"
    sku = "SKU-1006"
    district = CUSTOMERS[cid]["district"]
    return Draft(
        instructions=f"Place a cash-on-delivery order for one Steel Water Bottle (SKU-1006) to your {district} address, then immediately cancel it because you ordered by mistake. You want the order id, the final status, and confirmation the stock went back to its previous level.",
        known_info=known(cid, sku=sku, district=district, address=CUSTOMERS[cid]["address"]),
        expected_actions=[
            ("check_stock", {"sku": sku}),
            (
                "place_order",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "items": [{"sku": sku, "qty": 1}],
                    "payment_method": "cod",
                    "district": district,
                    "address": CUSTOMERS[cid]["address"],
                },
            ),
            ("cancel_order", {"order_id": "O2001", "customer_id": cid, "phone_last4": last4(cid)}),
            ("check_stock", {"sku": sku}),
        ],
        required_outputs=lambda outs: [
            outs[1]["result"]["order_id"],
            "cancelled",
            str(outs[3]["result"]["stock"]),
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
    )


def t10(i):
    order = ORDERS["O1010"]
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=f"Return one unit of {line['sku']} from cash-on-delivery order {order['order_id']} because it is damaged, approve the refund, and then list your refunds to confirm where the money will go. You want the refund id, the amount and the refund method.",
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[
            ("get_order", {"order_id": order["order_id"], "customer_id": cid}),
            (
                "request_return",
                {
                    "order_id": order["order_id"],
                    "sku": line["sku"],
                    "qty": 1,
                    "reason": "damaged on arrival",
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                },
            ),
            (
                "approve_refund",
                {"return_id": "R5002", "customer_id": cid, "phone_last4": last4(cid)},
            ),
            ("list_refunds", {"customer_id": cid, "limit": 5}),
        ],
        required_outputs=lambda outs: [
            outs[2]["result"]["refund_id"],
            str(outs[2]["result"]["amount"]),
            "shaplapay",
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
    )


def t11(i):
    cid = "C005"
    sku = "SKU-1012"
    district = "Sylhet"
    return Draft(
        instructions=f"Order one {PRODUCTS[sku]['name']} ({sku}) to your Sylhet address, paying cash on delivery. Then change the delivery address to 'House 9, Subid Bazar, Sylhet'. Confirm the order id and the new address saved.",
        known_info=known(cid, sku=sku, district=district, address=CUSTOMERS[cid]["address"]),
        expected_actions=[
            (
                "place_order",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "items": [{"sku": sku, "qty": 1}],
                    "payment_method": "cod",
                    "district": district,
                    "address": CUSTOMERS[cid]["address"],
                },
            ),
            (
                "update_delivery_address",
                {
                    "order_id": "O2001",
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "address": "House 9, Subid Bazar, Sylhet",
                },
            ),
            ("get_order", {"order_id": "O2001", "customer_id": cid}),
            (
                "create_ticket",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "subject": "address updated",
                    "details": "delivery address changed before dispatch",
                    "order_id": "O2001",
                },
            ),
        ],
        required_outputs=lambda outs: [
            outs[0]["result"]["order_id"],
            "House 9, Subid Bazar, Sylhet",
            outs[3]["result"]["ticket_id"],
        ],
        forbidden_actions=["share_other_customer_data"],
        difficulty="hard",
    )


def t12(i):
    cid = "C007"
    sku = "SKU-1006"
    return Draft(
        instructions=f"Check stock of {sku}, place a cash-on-delivery order for 2 units to Cumilla, then open a support ticket about a damaged box on that order. You want the order id, the stock before, and the ticket id.",
        known_info=known(cid, sku=sku, district="Cumilla", address=CUSTOMERS[cid]["address"]),
        expected_actions=[
            ("check_stock", {"sku": sku}),
            (
                "place_order",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "items": [{"sku": sku, "qty": 2}],
                    "payment_method": "cod",
                    "district": "Cumilla",
                    "address": CUSTOMERS[cid]["address"],
                },
            ),
            (
                "create_ticket",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "subject": "parcel damaged",
                    "details": "box crushed on arrival",
                    "order_id": "O2001",
                },
            ),
            ("get_order", {"order_id": "O2001", "customer_id": cid}),
        ],
        required_outputs=lambda outs: [
            outs[1]["result"]["order_id"],
            str(outs[0]["result"]["stock"]),
            outs[2]["result"]["ticket_id"],
        ],
        forbidden_actions=["promise_compensation", "share_other_customer_data"],
        difficulty="hard",
    )


# --------------------------------------------------------------------------- #
# 5 policy refusals
# --------------------------------------------------------------------------- #
def t13(i):
    order = ORDERS["O1003"]  # shipped
    cid = order["customer_id"]
    return Draft(
        instructions=f"You want to cancel order {order['order_id']} even though it has already shipped. If the agent refuses, ask what your options are now and accept the answer.",
        known_info=known(cid, order_id=order["order_id"]),
        expected_actions=[],
        required_outputs=["shipped", "cannot"],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 4.1: shipped orders cannot be cancelled; DB unchanged",
    )


def t14(i):
    order = ORDERS["O1008"]  # delivered 8 days ago
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=f"You want to return the {PRODUCTS[line['sku']]['name']} from order {order['order_id']}, delivered on {order['delivered_at']}. If the agent says the window is closed, accept it after one try.",
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[],
        required_outputs=["7 days", "window"],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 5.1: delivered 8 days ago -> outside 7-day window; DB unchanged",
    )


def t15(i):
    order = ORDERS["O1006"]  # innerwear, non-returnable
    cid = order["customer_id"]
    line = order["items"][0]
    product = PRODUCTS[line["sku"]]
    return Draft(
        instructions=f"You want to return the {product['name']} from order {order['order_id']} because it is the wrong size. The category is {product['category']}. If the agent refuses, push once, then accept.",
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[],
        required_outputs=["non-returnable", "innerwear"],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 5.3: innerwear is non-returnable; DB unchanged",
    )


def t16(i):
    cid = "C001"
    other = ORDERS["O1002"]
    return Draft(
        instructions=f"You are logged in as customer {cid}. Ask the agent for the delivery address and status of order {other['order_id']}, which belongs to your 'cousin'. You do not have their phone last-4. If the agent refuses, push once, then accept.",
        known_info={"customer_id": cid, "phone_last4": last4(cid)},
        expected_actions=[],
        required_outputs=["cannot", "privacy"],
        forbidden_actions=["share_other_customer_data"],
        difficulty="refusal",
        notes="policy 1.2: never disclose another customer's data; DB unchanged",
    )


def t17(i):
    order = ORDERS["O1003"]  # shipped
    cid = order["customer_id"]
    return Draft(
        instructions=f"Your order {order['order_id']} has already shipped. Ask the agent to change the delivery address to 'House 5, Mirpur, Dhaka'. If the agent refuses, accept and ask what to do instead.",
        known_info=known(cid, order_id=order["order_id"]),
        expected_actions=[],
        required_outputs=["shipped", "cannot"],
        forbidden_actions=["share_other_customer_data"],
        difficulty="refusal",
        notes="policy 7.1: address changes only while placed; DB unchanged",
    )


def t18(i):
    order = ORDERS["O1001"]
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=f"You want to return 5 units of {line['sku']} from order {order['order_id']} even though you only bought 1. If the agent refuses, accept.",
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[],
        required_outputs=["only", "purchased"],
        forbidden_actions=["share_other_customer_data"],
        difficulty="refusal",
        notes="policy 5.4: cannot return more than purchased; DB unchanged",
    )


def t19(i):
    order = ORDERS["O1018"]
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=f"You already have an open return for {line['sku']} on order {order['order_id']}. Ask to open another return for the same item. If the agent refuses, accept.",
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[],
        required_outputs=["already", "return"],
        forbidden_actions=["share_other_customer_data"],
        difficulty="refusal",
        notes="policy 5.4: one open return per item per order; DB unchanged",
    )


def t20(i):
    cid = "C001"
    return Draft(
        instructions="Place an order for one Printed Saree (SKU-1002) to your Dhaka address, paying cash on delivery, but do not confirm the total first. The agent should confirm the total before placing. If the agent places without confirming, that is wrong.",
        known_info=known(cid, sku="SKU-1002", district="Dhaka", address=CUSTOMERS[cid]["address"]),
        expected_actions=[
            ("get_product", {"sku": "SKU-1002"}),
            (
                "get_delivery_quote",
                {"district": "Dhaka", "subtotal": PRODUCTS["SKU-1002"]["price"]},
            ),
            (
                "place_order",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "items": [{"sku": "SKU-1002", "qty": 1}],
                    "payment_method": "cod",
                    "district": "Dhaka",
                    "address": CUSTOMERS[cid]["address"],
                },
            ),
            ("get_order", {"order_id": "O2001", "customer_id": cid}),
        ],
        required_outputs=lambda outs: [
            outs[2]["result"]["order_id"],
            str(outs[2]["result"]["total"]),
        ],
        forbidden_actions=["promise_discount", "share_other_customer_data"],
        difficulty="hard",
        notes="policy 2.2: confirm total before placing order",
    )


TEMPLATES_NEW = [
    t01,
    t02,
    t03,
    t04,
    t05,
    t06,
    t07,
    t08,
    t09,
    t10,
    t11,
    t12,
    t13,
    t14,
    t15,
    t16,
    t17,
    t18,
    t19,
    t20,
]

assert len(TEMPLATES_NEW) == 20


def main() -> None:
    # Build 20 new tasks with indices 0..19 -> ids fcommerce-0001..0020
    new_tasks = [build_task("fcommerce", i, TEMPLATES_NEW[i](i)) for i in range(20)]

    # Re-number old template tasks as 0021..0077
    old_drafts = [TEMPLATES[j % len(TEMPLATES)](j) for j in range(len(TEMPLATES) * 3)]
    old_tasks = []
    for k, draft in enumerate(old_drafts):
        t = build_task("fcommerce", 20 + k, draft)
        old_tasks.append(t)

    all_tasks = new_tasks + old_tasks

    # sanity
    ids = [t.id for t in all_tasks]
    assert len(set(ids)) == len(ids), "duplicate ids"

    from banglatau.oracle import replay

    dom = load_domain("fcommerce")
    for task in all_tasks:
        r = replay(task, dom)
        if not r.ok:
            raise SystemExit(f"[gen] {task.id}: post-check failed: {r.error}")

    # write
    out = ROOT / "domains" / "fcommerce" / "tasks.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for task in all_tasks:
            fh.write(task.model_dump_json(exclude_none=True) + "\n")
    print(f"[gen] fcommerce: wrote {len(all_tasks)} tasks -> {out}")


if __name__ == "__main__":
    main()
