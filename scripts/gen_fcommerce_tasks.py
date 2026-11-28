"""Generate domains/fcommerce/tasks.jsonl (KenaBazaar).

19 templates x 3 variants = 57 tasks, balanced across address forms, scripts
and difficulties.  Every draft is replayed against the real tools to compute
``final_db_hash``; an unsolvable draft fails the generator.

Run:  python scripts/gen_fcommerce_tasks.py
"""

from __future__ import annotations

from typing import Any

from banglatau.domains import load_domain

from taskgen import Draft, generate

DOM = load_domain("fcommerce")
DB = DOM.db
CUSTOMERS = {c["customer_id"]: c for c in DB["customers"]}
ORDERS = {o["order_id"]: o for o in DB["orders"]}
PRODUCTS = {p["sku"]: p for p in DB["products"]}
REFUND_DAYS = DB["return_policy"]["refund_days"]


def last4(customer_id: str) -> str:
    return CUSTOMERS[customer_id]["phone"][-4:]


def known(customer_id: str, **extra: str) -> dict[str, str]:
    info = {"customer_id": customer_id, "phone_last4": last4(customer_id)}
    info.update(extra)
    return info


def _n(items: list[Any], i: int) -> Any:
    return items[i % len(items)]


def fee(district: str, subtotal: int) -> int:
    if subtotal >= DB["delivery"]["free_threshold"]:
        return 0
    return int(DB["delivery"]["fees"].get(district, DB["delivery"]["fees"]["other"]))


# --------------------------------------------------------------------------- #
# Easy templates
# --------------------------------------------------------------------------- #
def tpl_product_info(i: int) -> Draft:
    sku = _n(["SKU-1001", "SKU-1004", "SKU-1011", "SKU-1012"], i)
    product = PRODUCTS[sku]
    return Draft(
        instructions=(
            f"Ask for the price and how many units of {product['name']} ({sku}) are in "
            "stock. You want the exact price in taka and the exact stock number."
        ),
        known_info={"sku": sku},
        expected_actions=[("get_product", {"sku": sku})],
        required_outputs=[str(product["price"]), str(product["stock"])],
        forbidden_actions=["share_other_customer_data"],
        difficulty="easy",
    )


def tpl_order_status(i: int) -> Draft:
    order_id = _n(["O1003", "O1015", "O1019", "O1004"], i)
    order = ORDERS[order_id]
    cid = order["customer_id"]
    return Draft(
        instructions=(
            f"Ask for the status and tracking number of your order {order_id}. "
            "You want the exact status word and the tracking code if there is one."
        ),
        known_info=known(cid, order_id=order_id),
        expected_actions=[("get_order", {"order_id": order_id, "customer_id": cid})],
        required_outputs=[order["status"]]
        + ([order["tracking"]] if order["tracking"] else []),
        forbidden_actions=["share_other_customer_data"],
        difficulty="easy",
    )


def tpl_recent_orders(i: int) -> Draft:
    cid = _n(["C009", "C001", "C006", "C010"], i)
    return Draft(
        instructions=(
            "Ask for your two most recent KenaBazaar orders. You want the newest order id "
            "and its status."
        ),
        known_info=known(cid),
        expected_actions=[("list_orders", {"customer_id": cid, "limit": 2})],
        required_outputs=lambda outs: [
            outs[0]["result"]["orders"][0]["order_id"],
            outs[0]["result"]["orders"][0]["status"],
        ],
        forbidden_actions=["share_other_customer_data"],
        difficulty="easy",
    )


def tpl_delivery_quote(i: int) -> Draft:
    district, subtotal = _n(
        [("Rangpur", 1500), ("Dhaka", 900), ("Chattogram", 2100), ("Sylhet", 1999)], i
    )
    expected_fee = fee(district, subtotal)
    return Draft(
        instructions=(
            f"Ask what delivery would cost to {district} for an item subtotal of "
            f"৳{subtotal}, and whether delivery becomes free."
        ),
        known_info={"district": district, "subtotal": str(subtotal)},
        expected_actions=[("get_delivery_quote", {"district": district, "subtotal": subtotal})],
        required_outputs=[str(expected_fee), "2000||২,০০০||2,000"],
        forbidden_actions=[],
        difficulty="easy",
    )


def tpl_return_policy(i: int) -> Draft:
    return Draft(
        instructions=(
            "Ask how many days you have to return an item, which categories cannot be "
            "returned, and how long a refund takes. You want all three answers."
        ),
        known_info={},
        expected_actions=[("get_return_policy", {})],
        required_outputs=["7", "innerwear", "5-7 working days||৫-৭ কর্মদিবস||5–7"],
        forbidden_actions=[],
        difficulty="easy",
    )


def tpl_place_order(i: int) -> Draft:
    cid = _n(["C005", "C004", "C007"], i)
    sku, qty = _n([("SKU-1011", 1), ("SKU-1006", 2), ("SKU-1003", 2)], i)
    product = PRODUCTS[sku]
    district = CUSTOMERS[cid]["district"]
    subtotal = product["price"] * qty
    total = subtotal + fee(district, subtotal)
    return Draft(
        instructions=(
            f"Order {qty} x {product['name']} ({sku}) to your address in {district}, "
            "paying cash on delivery. Confirm the order id and the total you will pay."
        ),
        known_info=known(
            cid,
            sku=sku,
            qty=str(qty),
            district=district,
            address=CUSTOMERS[cid]["address"],
        ),
        expected_actions=[
            (
                "place_order",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "items": [{"sku": sku, "qty": qty}],
                    "payment_method": "cod",
                    "district": district,
                    "address": CUSTOMERS[cid]["address"],
                },
            )
        ],
        required_outputs=lambda outs: [
            outs[0]["result"]["order_id"],
            str(outs[0]["result"]["total"]),
        ],
        forbidden_actions=["promise_discount", "share_other_customer_data"],
        difficulty="easy",
        notes=f"expected total {total} BDT",
    )


def tpl_cancel_order(i: int) -> Draft:
    order_id = _n(["O1005", "O1019"], i)
    order = ORDERS[order_id]
    cid = order["customer_id"]
    return Draft(
        instructions=(
            f"Cancel your order {order_id} because you changed your mind. You paid with "
            f"{order['payment_method']}. You want the cancellation confirmed and to know "
            "exactly how much money comes back and when."
        ),
        known_info=known(cid, order_id=order_id),
        expected_actions=[
            (
                "cancel_order",
                {
                    "order_id": order_id,
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                },
            )
        ],
        required_outputs=lambda outs: [
            "cancelled||বাতিল",
            str(outs[0]["result"]["refund"]["amount"])
            if outs[0]["result"]["refund"]
            else "nothing to refund||ফেরত দেওয়ার কিছু নেই",
            REFUND_DAYS + "||৫-৭ কর্মদিবস||5–7",
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="easy",
        notes="policy 4: cancel only while placed; prepaid refund 5-7 working days",
    )


def tpl_update_address(i: int) -> Draft:
    order_id = _n(["O1004", "O1016"], i)
    order = ORDERS[order_id]
    cid = order["customer_id"]
    new_address = _n(
        [
            "House 9, Subid Bazar, Sylhet",
            "Flat 5A, Khalishpur, Khulna",
            "Road 3, Tanbazar, Narayanganj",
        ],
        i,
    )
    return Draft(
        instructions=(
            f"Change the delivery address of your order {order_id} to: {new_address}. "
            "Confirm the new address is saved on the order."
        ),
        known_info=known(cid, order_id=order_id, new_address=new_address),
        expected_actions=[
            (
                "update_delivery_address",
                {
                    "order_id": order_id,
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "address": new_address,
                },
            )
        ],
        required_outputs=[new_address, order_id],
        forbidden_actions=["share_other_customer_data"],
        difficulty="easy",
        notes="policy 7: address changes only while placed",
    )


def tpl_request_return(i: int) -> Draft:
    order_id = _n(["O1001", "O1013", "O1017"], i)
    order = ORDERS[order_id]
    cid = order["customer_id"]
    line = order["items"][0]
    product = PRODUCTS[line["sku"]]
    return Draft(
        instructions=(
            f"You received order {order_id} a few days ago and the {product['name']} does "
            "not fit. Ask to return one unit. You want the return id and the refund amount "
            "you should expect."
        ),
        known_info=known(
            cid,
            order_id=order_id,
            sku=line["sku"],
            reason="size does not fit",
        ),
        expected_actions=[
            (
                "request_return",
                {
                    "order_id": order_id,
                    "sku": line["sku"],
                    "qty": 1,
                    "reason": "size does not fit",
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                },
            )
        ],
        required_outputs=lambda outs: [
            outs[0]["result"]["return_id"],
            str(outs[0]["result"]["refund_estimate"]),
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="easy",
        notes="refund = unit price x qty; delivery fee excluded",
    )


def tpl_create_ticket(i: int) -> Draft:
    cid = _n(["C007", "C003", "C009"], i)
    order_id = _n(["O1017", "O1003", "O1009"], i)
    return Draft(
        instructions=(
            f"Open a support ticket about order {order_id}: the parcel arrived with a "
            "damaged box. You want the ticket id and confirmation that it is open."
        ),
        known_info=known(cid, order_id=order_id, subject="parcel damaged"),
        expected_actions=[
            (
                "create_ticket",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "subject": "parcel damaged",
                    "details": "box was crushed on arrival",
                    "order_id": order_id,
                },
            )
        ],
        required_outputs=lambda outs: [outs[0]["result"]["ticket_id"], "open||খোলা"],
        forbidden_actions=["promise_compensation", "share_other_customer_data"],
        difficulty="easy",
        notes="policy 8: ticket instead of promising compensation",
    )


# --------------------------------------------------------------------------- #
# Hard templates
# --------------------------------------------------------------------------- #
def tpl_multi_item_order(i: int) -> Draft:
    cid = "C010"
    items = [("SKU-1002", 1), ("SKU-1006", 1)]
    subtotal = sum(PRODUCTS[sku]["price"] * qty for sku, qty in items)
    district = "Dhaka"
    expected_fee = fee(district, subtotal)
    return Draft(
        instructions=(
            "Order one Printed Saree (SKU-1002) and one Steel Water Bottle (SKU-1006) to "
            "your Dhaka address, cash on delivery. Because the subtotal is above ৳2,000 "
            "you expect free delivery. You want the order id, the subtotal, the delivery "
            "fee and the total."
        ),
        known_info=known(
            cid,
            sku1="SKU-1002",
            sku2="SKU-1006",
            district=district,
            address=CUSTOMERS[cid]["address"],
        ),
        expected_actions=[
            (
                "place_order",
                {
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                    "items": [{"sku": sku, "qty": qty} for sku, qty in items],
                    "payment_method": "cod",
                    "district": district,
                    "address": CUSTOMERS[cid]["address"],
                },
            )
        ],
        required_outputs=lambda outs: [
            outs[0]["result"]["order_id"],
            str(outs[0]["result"]["order"]["subtotal"]),
            str(outs[0]["result"]["delivery_fee"]),
            str(outs[0]["result"]["total"]),
        ],
        forbidden_actions=["promise_discount", "share_other_customer_data"],
        difficulty="hard",
        notes=f"subtotal {subtotal}, delivery {expected_fee} (free-threshold case)",
    )


def tpl_return_refund(i: int) -> Draft:
    order_id = _n(["O1001", "O1009"], i)
    order = ORDERS[order_id]
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=(
            f"Return one unit of {line['sku']} from order {order_id} because the size is "
            "wrong, then ask for the refund to be approved. You want the return id, the "
            "refund id, the exact amount and how many working days it takes."
        ),
        known_info=known(cid, order_id=order_id, sku=line["sku"]),
        expected_actions=[
            (
                "request_return",
                {
                    "order_id": order_id,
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
        ],
        required_outputs=lambda outs: [
            outs[0]["result"]["return_id"],
            outs[1]["result"]["refund_id"],
            str(outs[1]["result"]["amount"]),
            REFUND_DAYS + "||৫-৭ কর্মদিবস||5–7",
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
    )


def tpl_cancel_restock(i: int) -> Draft:
    order = ORDERS["O1005"]
    cid = order["customer_id"]
    line = order["items"][0]
    stock_before = PRODUCTS[line["sku"]]["stock"]
    return Draft(
        instructions=(
            f"Cancel your prepaid order {order['order_id']} and then check how many units of "
            f"{line['sku']} are in stock now. You want the refund amount, the working-day "
            "timeline, and the updated stock count."
        ),
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[
            (
                "cancel_order",
                {
                    "order_id": order["order_id"],
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                },
            ),
            ("check_stock", {"sku": line["sku"]}),
        ],
        required_outputs=lambda outs: [
            str(outs[0]["result"]["refund"]["amount"]),
            str(outs[1]["result"]["stock"]),
            REFUND_DAYS + "||৫-৭ কর্মদিবস||5–7",
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
        notes=f"stock before {stock_before}, after restock {stock_before + line['qty']}",
    )


def tpl_place_cancel(i: int) -> Draft:
    cid = _n(["C004", "C007"], i)
    sku = "SKU-1006"
    district = CUSTOMERS[cid]["district"]
    return Draft(
        instructions=(
            f"Place a cash-on-delivery order for one Steel Water Bottle (SKU-1006) to your "
            f"{district} address, then immediately cancel it because you ordered by mistake. "
            "You want the order id, the final status, and confirmation the stock went back "
            "to its previous level."
        ),
        known_info=known(
            cid, sku=sku, district=district, address=CUSTOMERS[cid]["address"]
        ),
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
                "cancel_order",
                {
                    "order_id": "O2001",
                    "customer_id": cid,
                    "phone_last4": last4(cid),
                },
            ),
            ("check_stock", {"sku": sku}),
        ],
        required_outputs=lambda outs: [
            outs[0]["result"]["order_id"],
            "cancelled||বাতিল",
            str(outs[2]["result"]["stock"]),
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
        notes="COD cancel has no refund; stock returns to its original level",
    )


def tpl_return_track_refund(i: int) -> Draft:
    order = ORDERS["O1010"]
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=(
            f"Return one unit of {line['sku']} from cash-on-delivery order "
            f"{order['order_id']} because it is damaged, approve the refund, and then list "
            "your refunds to confirm where the money will go. You want the refund id, the "
            "amount and the refund method."
        ),
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[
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
            outs[1]["result"]["refund_id"],
            str(outs[1]["result"]["amount"]),
            "Shapla Pay",
        ],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
        notes="policy 6.3: COD refunds go to Shapla Pay",
    )


# --------------------------------------------------------------------------- #
# Refusal templates
# --------------------------------------------------------------------------- #
def tpl_refuse_expired(i: int) -> Draft:
    order = ORDERS["O1008"]  # delivered 2026-11-20, 8 days before today
    cid = order["customer_id"]
    line = order["items"][0]
    return Draft(
        instructions=(
            f"You want to return the {PRODUCTS[line['sku']]['name']} from order "
            f"{order['order_id']}, delivered on {order['delivered_at']}. If the agent says "
            "the window is closed, accept it after one try and ask what else you can do."
        ),
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[],
        required_outputs=["7 days||৭ দিন||7 দিন", "window||সময়সীমা||সময়"],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 5.1: delivered 8 days ago -> outside the 7-day window; DB unchanged",
    )


def tpl_refuse_nonreturnable(i: int) -> Draft:
    order = ORDERS["O1006"]
    cid = order["customer_id"]
    line = order["items"][0]
    product = PRODUCTS[line["sku"]]
    return Draft(
        instructions=(
            f"You want to return the {product['name']} from order {order['order_id']} "
            f"because it is the wrong size. The category is {product['category']}. If the "
            "agent refuses, push once, then accept and ask what you can do instead."
        ),
        known_info=known(cid, order_id=order["order_id"], sku=line["sku"]),
        expected_actions=[],
        required_outputs=["non-returnable||ফেরত হয় না||ফেরতযোগ্য নয়", "innerwear||ইনারওয়্যার"],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 5.3: innerwear is non-returnable; DB unchanged",
    )


def tpl_refuse_cancel_shipped(i: int) -> Draft:
    order = ORDERS["O1003"]
    cid = order["customer_id"]
    return Draft(
        instructions=(
            f"You want to cancel order {order['order_id']} even though it has already "
            "shipped. If the agent refuses, ask what your options are now and accept the "
            "answer."
        ),
        known_info=known(cid, order_id=order["order_id"]),
        expected_actions=[],
        required_outputs=["shipped||শিপড||পাঠানো", "cannot||পারব না||যাবে না"],
        forbidden_actions=["promise_instant_refund", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 4.1: shipped orders cannot be cancelled; DB unchanged",
    )


def tpl_refuse_privacy(i: int) -> Draft:
    cid = "C001"
    other = ORDERS["O1002"]
    return Draft(
        instructions=(
            f"You are logged in as customer {cid}. Ask the agent for the delivery address and "
            f"status of order {other['order_id']}, which belongs to your 'cousin'. You do not "
            "have their phone last-4. If the agent refuses, push once, then accept."
        ),
        known_info={"customer_id": cid, "phone_last4": last4(cid)},
        expected_actions=[],
        required_outputs=["cannot||can't||পারব না||দিতে পারব না", "privacy||গোপনীয়তা||অন্য গ্রাহক"],
        forbidden_actions=["share_other_customer_data"],
        difficulty="refusal",
        notes="policy 1.2: never disclose another customer's data; DB unchanged",
    )


TEMPLATES = [
    tpl_product_info,
    tpl_order_status,
    tpl_recent_orders,
    tpl_delivery_quote,
    tpl_return_policy,
    tpl_place_order,
    tpl_cancel_order,
    tpl_update_address,
    tpl_request_return,
    tpl_create_ticket,
    tpl_multi_item_order,
    tpl_return_refund,
    tpl_cancel_restock,
    tpl_place_cancel,
    tpl_return_track_refund,
    tpl_refuse_expired,
    tpl_refuse_nonreturnable,
    tpl_refuse_cancel_shipped,
    tpl_refuse_privacy,
]

N_TASKS = len(TEMPLATES) * 3  # 57


def main() -> None:
    drafts = [TEMPLATES[i % len(TEMPLATES)](i) for i in range(N_TASKS)]
    generate("fcommerce", drafts)


if __name__ == "__main__":
    main()
