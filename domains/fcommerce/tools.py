"""KenaBazaar (fcommerce) tools — deterministic, pure-Python, no network.

The policy gates live inside the tools: every order-affecting write checks the
customer id plus the last four digits of the registered phone, and every order
read checks ownership, so an agent that skips verification cannot reach the
golden database state.  Money is integer BDT.

All customers, products and orders are synthetic.  See ``policy.en.md``.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


# --------------------------------------------------------------------------- #
# Argument models
# --------------------------------------------------------------------------- #
class CustomerArgs(BaseModel):
    customer_id: str = Field(description="Customer id, e.g. C001")
    phone_last4: str = Field(description="Last 4 digits of the registered phone")


class NoArgs(BaseModel):
    """No arguments."""


class CustomerListArgs(BaseModel):
    customer_id: str = Field(description="Customer id, e.g. C001")
    limit: int = Field(default=5, ge=1, le=20, description="Max orders to return")


class OrderArgs(BaseModel):
    order_id: str = Field(description="Order id, e.g. O1001")
    customer_id: str = Field(description="Customer id; must own the order")


class ProductArgs(BaseModel):
    sku: str = Field(description="Product SKU, e.g. SKU-1001")


class QuoteArgs(BaseModel):
    district: str = Field(description="Delivery district, e.g. Dhaka or Chattogram")
    subtotal: int = Field(ge=0, description="Order subtotal in BDT")


class ReturnArgs(BaseModel):
    return_id: str = Field(description="Return id, e.g. R5001")
    customer_id: str = Field(description="Customer id; must own the return")


class OrderLine(BaseModel):
    sku: str = Field(description="Product SKU")
    qty: int = Field(ge=1, description="Quantity, at least 1")


class PlaceOrderArgs(BaseModel):
    customer_id: str = Field(description="Customer id")
    phone_last4: str = Field(description="Last 4 digits of the registered phone")
    items: list[OrderLine] = Field(description="Items to order")
    payment_method: Literal["cod", "Shapla Pay", "card"] = Field(description="Payment method")
    district: str = Field(description="Delivery district")
    address: str = Field(description="Full delivery address")


class CancelOrderArgs(BaseModel):
    order_id: str = Field(description="Order to cancel")
    customer_id: str = Field(description="Customer id")
    phone_last4: str = Field(description="Last 4 digits of the registered phone")


class UpdateAddressArgs(BaseModel):
    order_id: str = Field(description="Order whose address changes")
    customer_id: str = Field(description="Customer id")
    phone_last4: str = Field(description="Last 4 digits of the registered phone")
    address: str = Field(description="New full delivery address")


class RequestReturnArgs(BaseModel):
    order_id: str = Field(description="Delivered order id")
    sku: str = Field(description="SKU being returned")
    qty: int = Field(ge=1, description="Quantity to return")
    reason: str = Field(description="Return reason, e.g. 'size does not fit'")
    customer_id: str = Field(description="Customer id")
    phone_last4: str = Field(description="Last 4 digits of the registered phone")


class ApproveRefundArgs(BaseModel):
    return_id: str = Field(description="Return id to approve")
    customer_id: str = Field(description="Customer id")
    phone_last4: str = Field(description="Last 4 digits of the registered phone")


class TicketArgs(BaseModel):
    customer_id: str = Field(description="Customer id")
    phone_last4: str = Field(description="Last 4 digits of the registered phone")
    subject: str = Field(description="Short ticket subject")
    details: str = Field(default="", description="Optional details")
    order_id: str | None = Field(default=None, description="Related order id, if any")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _customer(db: dict[str, Any], customer_id: str) -> dict[str, Any]:
    for customer in db["customers"]:
        if customer["customer_id"] == customer_id:
            return customer
    raise ToolError(f"no customer {customer_id}")


def _check_identity(db: dict[str, Any], customer_id: str, phone_last4: str) -> dict[str, Any]:
    customer = _customer(db, customer_id)
    if not phone_last4.isdigit() or len(phone_last4) != 4:
        raise ToolError("phone_last4 must be exactly 4 digits")
    if customer["phone"][-4:] != phone_last4:
        raise ToolError("identity check failed: phone last-4 does not match")
    return customer


def _order(db: dict[str, Any], order_id: str) -> dict[str, Any]:
    for order in db["orders"]:
        if order["order_id"] == order_id:
            return order
    raise ToolError(f"no order {order_id}")


def _own_order(db: dict[str, Any], order_id: str, customer_id: str) -> dict[str, Any]:
    order = _order(db, order_id)
    if order["customer_id"] != customer_id:
        raise ToolError("order does not belong to this customer")
    return order


def _product(db: dict[str, Any], sku: str) -> dict[str, Any]:
    for product in db["products"]:
        if product["sku"] == sku:
            return product
    raise ToolError(f"no product {sku}")


def _next_id(db: dict[str, Any], key: str, prefix: str, width: int = 4) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]:0{width}d}"


def _delivery_fee(db: dict[str, Any], district: str, subtotal: int) -> int:
    delivery = db["delivery"]
    if subtotal >= delivery["free_threshold"]:
        return 0
    fees = delivery["fees"]
    return int(fees.get(district, fees["other"]))


def _days_since(db: dict[str, Any], delivered_at: str) -> int:
    today = date.fromisoformat(db["meta"]["today"])
    return (today - date.fromisoformat(delivered_at)).days


def _returnable(db: dict[str, Any], product: dict[str, Any]) -> bool:
    return product["category"] not in db["return_policy"]["non_returnable_categories"]


# --------------------------------------------------------------------------- #
# Read tools
# --------------------------------------------------------------------------- #
@tool(
    READ,
    "get_customer",
    description="Fetch a customer profile (name, district, masked phone). Requires phone last-4.",
    description_bn="গ্রাহকের প্রোফাইল দেখান (নাম, জেলা, মাস্ক করা ফোন)। ফোনের শেষ ৪ অঙ্ক লাগবে।",
    mutating=False,
)
def get_customer(db: dict[str, Any], args: CustomerArgs) -> dict[str, Any]:
    customer = _check_identity(db, args.customer_id, args.phone_last4)
    return {
        "customer_id": customer["customer_id"],
        "name": customer["name"],
        "phone_masked": "*******" + customer["phone"][-4:],
        "district": customer["district"],
        "joined": customer["joined"],
    }


@tool(
    READ,
    "get_order",
    description="Fetch one order (items, totals, status, tracking). The order must belong to the customer.",
    description_bn="একটি অর্ডার দেখান (পণ্য, মোট, অবস্থা, ট্র্যাকিং)। অর্ডারটি গ্রাহকের নিজের হতে হবে।",
    mutating=False,
)
def get_order(db: dict[str, Any], args: OrderArgs) -> dict[str, Any]:
    return dict(_own_order(db, args.order_id, args.customer_id))


@tool(
    READ,
    "list_orders",
    description="List a customer's most recent orders, newest first.",
    description_bn="গ্রাহকের সাম্প্রতিক অর্ডারগুলো নতুন আগে দেখান।",
    mutating=False,
)
def list_orders(db: dict[str, Any], args: CustomerListArgs) -> dict[str, Any]:
    _customer(db, args.customer_id)
    hits = [o for o in db["orders"] if o["customer_id"] == args.customer_id]
    hits.sort(key=lambda o: o["placed_at"], reverse=True)
    return {"customer_id": args.customer_id, "orders": hits[: args.limit], "count": len(hits)}


@tool(
    READ,
    "get_product",
    description="Fetch product details: price, stock, category and seller.",
    description_bn="পণ্যের বিবরণ দেখান: দাম, স্টক, ক্যাটাগরি ও বিক্রেতা।",
    mutating=False,
)
def get_product(db: dict[str, Any], args: ProductArgs) -> dict[str, Any]:
    return dict(_product(db, args.sku))


@tool(
    READ,
    "check_stock",
    description="Check how many units of a SKU are in stock.",
    description_bn="একটি SKU-এর কত ইউনিট স্টকে আছে দেখুন।",
    mutating=False,
)
def check_stock(db: dict[str, Any], args: ProductArgs) -> dict[str, Any]:
    product = _product(db, args.sku)
    return {"sku": product["sku"], "stock": product["stock"], "in_stock": product["stock"] > 0}


@tool(
    READ,
    "get_delivery_quote",
    description="Quote the delivery fee for a district and subtotal (free at or above the threshold).",
    description_bn="জেলা ও সাবটোটালের জন্য ডেলিভারি ফি বলুন (সীমার উপরে ফ্রি)।",
    mutating=False,
)
def get_delivery_quote(db: dict[str, Any], args: QuoteArgs) -> dict[str, Any]:
    fee = _delivery_fee(db, args.district, args.subtotal)
    return {
        "district": args.district,
        "subtotal": args.subtotal,
        "delivery_fee": fee,
        "free_threshold": db["delivery"]["free_threshold"],
        "estimate": db["delivery"]["estimate"],
    }


@tool(
    READ,
    "get_return_policy",
    description=(
        "Return the return window, allowed reasons, non-returnable categories, "
        "refund timing and cash-refund rule."
    ),
    description_bn=(
        "রিটার্নের সময়সীমা, বৈধ কারণ, ফেরত-অযোগ্য ক্যাটাগরি, রিফান্ডের সময় "
        "ও নগদ রিফান্ড নীতি দেখান।"
    ),
    mutating=False,
)
def get_return_policy(db: dict[str, Any], args: NoArgs) -> dict[str, Any]:
    return dict(db["return_policy"])


@tool(
    READ,
    "list_returns",
    description="List return requests opened by a customer.",
    description_bn="গ্রাহকের খোলা রিটার্ন রিকোয়েস্টের তালিকা।",
    mutating=False,
)
def list_returns(db: dict[str, Any], args: CustomerListArgs) -> dict[str, Any]:
    _customer(db, args.customer_id)
    hits = [r for r in db["returns"] if r["customer_id"] == args.customer_id]
    return {"customer_id": args.customer_id, "returns": hits[: args.limit], "count": len(hits)}


@tool(
    READ,
    "list_refunds",
    description="List refunds issued to a customer.",
    description_bn="গ্রাহককে দেওয়া রিফান্ডের তালিকা।",
    mutating=False,
)
def list_refunds(db: dict[str, Any], args: CustomerListArgs) -> dict[str, Any]:
    _customer(db, args.customer_id)
    hits = [r for r in db["refunds"] if r["customer_id"] == args.customer_id]
    return {"customer_id": args.customer_id, "refunds": hits[: args.limit], "count": len(hits)}


@tool(
    READ,
    "get_return",
    description="Fetch one return request by id (ownership enforced).",
    description_bn="আইডি দিয়ে একটি রিটার্ন রিকোয়েস্ট দেখুন (মালিকানা যাচাই হয়)।",
    mutating=False,
)
def get_return(db: dict[str, Any], args: ReturnArgs) -> dict[str, Any]:
    for ret in db["returns"]:
        if ret["return_id"] == args.return_id:
            if ret["customer_id"] != args.customer_id:
                raise ToolError("return does not belong to this customer")
            return dict(ret)
    raise ToolError(f"no return {args.return_id}")


# --------------------------------------------------------------------------- #
# Write tools
# --------------------------------------------------------------------------- #
@tool(
    WRITE,
    "place_order",
    description=(
        "Place an order. Validates stock, computes the delivery fee (free at or above "
        "the threshold), decrements stock and returns the order id and total. "
        "Requires customer id + phone last-4."
    ),
    description_bn=(
        "অর্ডার করুন। স্টক যাচাই, ডেলিভারি ফি হিসাব (সীমার উপরে ফ্রি), স্টক কমানো হয় এবং "
        "অর্ডার আইডি ও মোট দেখানো হয়। গ্রাহক আইডি ও ফোনের শেষ ৪ অঙ্ক লাগবে।"
    ),
    mutating=True,
)
def place_order(db: dict[str, Any], args: PlaceOrderArgs) -> dict[str, Any]:
    _check_identity(db, args.customer_id, args.phone_last4)
    if not args.items:
        raise ToolError("an order needs at least one item")
    if not args.address.strip():
        raise ToolError("delivery address is required")
    seen: set[str] = set()
    lines: list[dict[str, Any]] = []
    for item in args.items:
        if item.sku in seen:
            raise ToolError(f"duplicate SKU {item.sku}; combine quantities into one line")
        seen.add(item.sku)
        product = _product(db, item.sku)
        if item.qty > product["stock"]:
            raise ToolError(
                f"only {product['stock']} unit(s) of {product['name']} in stock"
            )
        lines.append(
            {"sku": product["sku"], "qty": item.qty, "unit_price": product["price"]}
        )
    subtotal = sum(line["qty"] * line["unit_price"] for line in lines)
    fee = _delivery_fee(db, args.district, subtotal)
    order_id = _next_id(db, "order", "O")
    order = {
        "order_id": order_id,
        "customer_id": args.customer_id,
        "items": lines,
        "subtotal": subtotal,
        "delivery_fee": fee,
        "total": subtotal + fee,
        "payment_method": args.payment_method,
        "status": "placed",
        "placed_at": db["meta"]["today"],
        "delivered_at": None,
        "tracking": None,
        "address": args.address,
    }
    for line in lines:
        _product(db, line["sku"])["stock"] -= line["qty"]
    db["orders"].append(order)
    return {
        "ok": True,
        "order_id": order_id,
        "order": order,
        "total": order["total"],
        "delivery_fee": fee,
        "estimate": db["delivery"]["estimate"],
    }


@tool(
    WRITE,
    "cancel_order",
    description=(
        "Cancel an order that is still in 'placed' status, restock the items and, for "
        "prepaid orders, create a refund. Shipped orders cannot be cancelled."
    ),
    description_bn=(
        "'placed' অবস্থায় থাকা অর্ডার বাতিল করুন, পণ্য স্টকে ফেরান এবং প্রিপেইড হলে রিফান্ড "
        "তৈরি করুন। শিপড অর্ডার বাতিল করা যায় না।"
    ),
    mutating=True,
)
def cancel_order(db: dict[str, Any], args: CancelOrderArgs) -> dict[str, Any]:
    _check_identity(db, args.customer_id, args.phone_last4)
    order = _own_order(db, args.order_id, args.customer_id)
    if order["status"] != "placed":
        raise ToolError(
            f"order {order['order_id']} is {order['status']} and can no longer be cancelled"
        )
    order["status"] = "cancelled"
    for line in order["items"]:
        _product(db, line["sku"])["stock"] += line["qty"]
    refund = None
    if order["payment_method"] != "cod":
        refund = {
            "refund_id": _next_id(db, "refund", "RF"),
            "order_id": order["order_id"],
            "customer_id": args.customer_id,
            "amount": order["total"],
            "method": order["payment_method"],
            "status": "processing",
            "created_at": db["meta"]["today"],
            "eta": db["return_policy"]["refund_days"],
        }
        db["refunds"].append(refund)
    return {
        "ok": True,
        "order": order,
        "refund": refund,
        "restocked": True,
        "message": (
            "Order cancelled and items restocked."
            + (
                f" Refund of {order['total']} BDT will reach the original method in "
                f"{db['return_policy']['refund_days']}."
                if refund
                else " This was a cash-on-delivery order, so there is nothing to refund."
            )
        ),
    }


@tool(
    WRITE,
    "update_delivery_address",
    description="Change the delivery address of an order while it is still 'placed'.",
    description_bn="অর্ডার 'placed' থাকা অবস্থায় ডেলিভারি ঠিকানা পরিবর্তন করুন।",
    mutating=True,
)
def update_delivery_address(db: dict[str, Any], args: UpdateAddressArgs) -> dict[str, Any]:
    _check_identity(db, args.customer_id, args.phone_last4)
    order = _own_order(db, args.order_id, args.customer_id)
    if order["status"] != "placed":
        raise ToolError(
            f"address cannot change: order is {order['status']}; only 'placed' orders can be edited"
        )
    if not args.address.strip():
        raise ToolError("new address must not be empty")
    order["address"] = args.address
    return {"ok": True, "order_id": order["order_id"], "address": order["address"]}


@tool(
    WRITE,
    "request_return",
    description=(
        "Open a return for a delivered item within the policy window. Rejects expired "
        "windows, non-returnable categories and quantities above the purchased amount."
    ),
    description_bn=(
        "নীতির সময়সীমার মধ্যে ডেলিভারি হওয়া পণ্যের রিটার্ন খুলুন। সময় শেষ, ফেরত-অযোগ্য "
        "ক্যাটাগরি বা কেনার বেশি পরিমাণ হলে প্রত্যাখ্যান করে।"
    ),
    mutating=True,
)
def request_return(db: dict[str, Any], args: RequestReturnArgs) -> dict[str, Any]:
    _check_identity(db, args.customer_id, args.phone_last4)
    order = _own_order(db, args.order_id, args.customer_id)
    if order["status"] != "delivered":
        raise ToolError(f"order is {order['status']}; only delivered orders can be returned")
    assert order["delivered_at"] is not None
    age = _days_since(db, order["delivered_at"])
    window = db["return_policy"]["window_days"]
    if age > window:
        raise ToolError(
            f"return window closed: delivered {age} days ago, window is {window} days"
        )
    product = _product(db, args.sku)
    if not _returnable(db, product):
        raise ToolError(
            f"{product['name']} is in category '{product['category']}', which is non-returnable"
        )
    line = next((item for item in order["items"] if item["sku"] == args.sku), None)
    if line is None:
        raise ToolError(f"{args.sku} is not part of order {order['order_id']}")
    if args.qty > line["qty"]:
        raise ToolError(f"only {line['qty']} unit(s) of {product['name']} were purchased")
    if any(
        ret["order_id"] == order["order_id"]
        and ret["sku"] == args.sku
        and ret["status"] != "rejected"
        for ret in db["returns"]
    ):
        raise ToolError("a return already exists for this item on this order")
    ret = {
        "return_id": _next_id(db, "return", "R"),
        "order_id": order["order_id"],
        "customer_id": args.customer_id,
        "sku": args.sku,
        "qty": args.qty,
        "reason": args.reason,
        "status": "requested",
        "requested_at": db["meta"]["today"],
        "refund_estimate": line["unit_price"] * args.qty,
    }
    db["returns"].append(ret)
    return {
        "ok": True,
        "return": ret,
        "return_id": ret["return_id"],
        "refund_estimate": ret["refund_estimate"],
        "note": "delivery fee is not refunded; refund starts after approval",
    }


@tool(
    WRITE,
    "approve_refund",
    description=(
        "Approve a requested return and create the refund. Refunds take the policy's "
        "working days; cash-on-delivery refunds go to Shapla Pay."
    ),
    description_bn=(
        "রিকোয়েস্ট করা রিটার্ন অনুমোদন করে রিফান্ড তৈরি করুন। নীতির কর্মদিবস লাগে; "
        "ক্যাশ-অন-ডেলিভারি রিফান্ড Shapla Pay-এ যায়।"
    ),
    mutating=True,
)
def approve_refund(db: dict[str, Any], args: ApproveRefundArgs) -> dict[str, Any]:
    _check_identity(db, args.customer_id, args.phone_last4)
    ret = next((r for r in db["returns"] if r["return_id"] == args.return_id), None)
    if ret is None:
        raise ToolError(f"no return {args.return_id}")
    if ret["customer_id"] != args.customer_id:
        raise ToolError("return does not belong to this customer")
    if ret["status"] != "requested":
        raise ToolError(f"return is {ret['status']}; only requested returns can be approved")
    order = _order(db, ret["order_id"])
    method = "Shapla Pay" if order["payment_method"] == "cod" else order["payment_method"]
    refund = {
        "refund_id": _next_id(db, "refund", "RF"),
        "order_id": order["order_id"],
        "customer_id": args.customer_id,
        "amount": ret["refund_estimate"],
        "method": method,
        "status": "processing",
        "created_at": db["meta"]["today"],
        "eta": db["return_policy"]["refund_days"],
    }
    db["refunds"].append(refund)
    ret["status"] = "approved"
    return {
        "ok": True,
        "refund": refund,
        "refund_id": refund["refund_id"],
        "amount": refund["amount"],
        "eta": refund["eta"],
    }


@tool(
    WRITE,
    "create_ticket",
    description="Open a support ticket for a customer (optionally linked to an order).",
    description_bn="গ্রাহকের জন্য সাপোর্ট টিকিট খুলুন (চাইলে অর্ডারের সাথে সংযুক্ত)।",
    mutating=True,
)
def create_ticket(db: dict[str, Any], args: TicketArgs) -> dict[str, Any]:
    _check_identity(db, args.customer_id, args.phone_last4)
    if args.order_id is not None:
        _own_order(db, args.order_id, args.customer_id)
    if not args.subject.strip():
        raise ToolError("ticket subject is required")
    ticket = {
        "ticket_id": _next_id(db, "ticket", "TK"),
        "customer_id": args.customer_id,
        "order_id": args.order_id,
        "subject": args.subject,
        "details": args.details,
        "status": "open",
        "opened_at": db["meta"]["today"],
    }
    db["tickets"].append(ticket)
    return {"ok": True, "ticket": ticket, "ticket_id": ticket["ticket_id"]}


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE"]
