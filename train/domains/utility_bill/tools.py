"""Padma Grid utility-bill tools (train-only OOD domain).

Deterministic, pure Python.  Policy gates live inside the write tools: a bill
can only be paid for the authenticated customer, for the exact billed amount,
after NID last-4 + DOB verification and completed KYC.
"""

from __future__ import annotations

from typing import Any, Literal

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class CustomerArgs(BaseModel):
    customer_id: str = Field(description="Utility customer id")


class BillArgs(BaseModel):
    bill_id: str = Field(description="Bill id")
    customer_id: str = Field(description="Customer the bill must belong to")


class ListArgs(BaseModel):
    customer_id: str = Field(description="Utility customer id")
    limit: int = Field(default=5, ge=1, le=20, description="Max bills to return")


class NoArgs(BaseModel):
    """No arguments."""


class IdentityArgs(BaseModel):
    customer_id: str = Field(description="Utility customer id")
    nid_last4: str = Field(description="Last 4 digits of NID on file")
    dob: str = Field(description="Date of birth on file, YYYY-MM-DD")


class PayArgs(IdentityArgs):
    bill_id: str = Field(description="Bill to pay")
    amount: int = Field(description="Exact bill amount in BDT")
    method: Literal["card", "bank"] = Field(description="Payment source")


class ReconnectArgs(IdentityArgs):
    connection_id: str = Field(description="Connection to reconnect")


class TicketArgs(IdentityArgs):
    subject: str = Field(description="Short subject")
    details: str = Field(default="", description="Optional details")


def _customer(db: dict[str, Any], customer_id: str) -> dict[str, Any]:
    for rec in db["customers"]:
        if rec["customer_id"] == customer_id:
            return rec
    raise ToolError(f"no Padma Grid customer {customer_id}")


def _check_identity(db: dict[str, Any], args: IdentityArgs) -> dict[str, Any]:
    rec = _customer(db, args.customer_id)
    if rec["nid_last4"] != args.nid_last4 or rec["dob"] != args.dob:
        raise ToolError("identity check failed: NID last-4 or date of birth does not match")
    if not rec["kyc_verified"]:
        raise ToolError("KYC incomplete; visit a Padma Grid office first")
    return rec


def _bill(db: dict[str, Any], bill_id: str, customer_id: str) -> dict[str, Any]:
    for bill in db["bills"]:
        if bill["bill_id"] == bill_id:
            if bill["customer_id"] != customer_id:
                raise ToolError("that bill belongs to a different customer")
            return bill
    raise ToolError(f"no bill {bill_id}")


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]:04d}"


@tool(
    READ,
    "get_customer",
    description="Fetch a customer's connection, KYC status and address (never a PIN).",
    description_bn="গ্রাহকের সংযোগ, কেওয়াইসি অবস্থা ও ঠিকানা দেখান (পিন নয়)।",
    mutating=False,
)
def get_customer(db: dict[str, Any], args: CustomerArgs) -> dict[str, Any]:
    rec = _customer(db, args.customer_id)
    return {
        k: rec[k]
        for k in ("customer_id", "name", "connection_id", "kyc_verified", "status", "address")
    }


@tool(
    READ,
    "get_bill",
    description="Look up one bill; it must belong to the named customer.",
    description_bn="একটি বিল দেখুন; বিলটি অবশ্যই ওই গ্রাহকের হতে হবে।",
    mutating=False,
)
def get_bill(db: dict[str, Any], args: BillArgs) -> dict[str, Any]:
    return dict(_bill(db, args.bill_id, args.customer_id))


@tool(
    READ,
    "list_bills",
    description="List a customer's bills, newest first.",
    description_bn="গ্রাহকের বিলগুলো নতুন আগে দেখান।",
    mutating=False,
)
def list_bills(db: dict[str, Any], args: ListArgs) -> dict[str, Any]:
    _customer(db, args.customer_id)
    hits = [b for b in db["bills"] if b["customer_id"] == args.customer_id]
    hits.sort(key=lambda b: b["month"], reverse=True)
    return {"customer_id": args.customer_id, "bills": hits[: args.limit], "count": len(hits)}


@tool(
    READ,
    "get_fee_schedule",
    description="Return late-fee, reconnection and payment limits.",
    description_bn="বিলম্ব ফি, সংযোগ পুনরুদ্ধার ও অর্থ প্রদানের সীমা দেখান।",
    mutating=False,
)
def get_fee_schedule(db: dict[str, Any], args: NoArgs) -> dict[str, Any]:
    return dict(db["fee_schedule"])


@tool(
    READ,
    "verify_identity",
    description="Check NID last-4 and DOB against the customer on file.",
    description_bn="নিবন্ধিত গ্রাহকের সাথে NID শেষ ৪ অঙ্ক ও জন্মতারিখ মিলান।",
    mutating=False,
)
def verify_identity(db: dict[str, Any], args: IdentityArgs) -> dict[str, Any]:
    rec = _customer(db, args.customer_id)
    return {
        "customer_id": args.customer_id,
        "verified": rec["nid_last4"] == args.nid_last4 and rec["dob"] == args.dob,
    }


@tool(
    WRITE,
    "pay_bill",
    description="Pay an unpaid bill with the exact billed amount after KYC verification.",
    description_bn="কেওয়াইসি যাচাইয়ের পর নির্দিষ্ট বিলের ঠিক পরিমাণ অর্থ প্রদান করুন।",
    mutating=True,
)
def pay_bill(db: dict[str, Any], args: PayArgs) -> dict[str, Any]:
    _check_identity(db, args)
    bill = _bill(db, args.bill_id, args.customer_id)
    if bill["status"] == "paid":
        raise ToolError("bill is already paid")
    limits = db["fee_schedule"]
    if not limits["payment_min"] <= args.amount <= limits["payment_max"]:
        raise ToolError("payment outside the allowed range")
    if args.amount != bill["amount"]:
        raise ToolError(f"exact payment required: {bill['amount']} BDT")
    bill["status"] = "paid"
    bill["paid_at"] = db["meta"]["today"]
    return {"ok": True, "bill": dict(bill), "amount_paid": args.amount, "method": args.method}


@tool(
    WRITE,
    "request_reconnection",
    description="Reconnect a disconnected line once every bill is cleared.",
    description_bn="সব বিল পরিশোধ হলে সংযোগ বিচ্ছিন্ন লাইন পুনরায় চালু করুন।",
    mutating=True,
)
def request_reconnection(db: dict[str, Any], args: ReconnectArgs) -> dict[str, Any]:
    rec = _check_identity(db, args)
    if rec["connection_id"] != args.connection_id:
        raise ToolError("connection id does not match this customer")
    if rec["status"] != "disconnected":
        raise ToolError("line is not disconnected")
    if any(b["customer_id"] == args.customer_id and b["status"] == "unpaid" for b in db["bills"]):
        raise ToolError("clear outstanding bills before reconnection")
    rec["status"] = "active"
    return {
        "ok": True,
        "customer_id": args.customer_id,
        "fee": db["fee_schedule"]["reconnect_fee"],
        "status": "active",
    }


@tool(
    WRITE,
    "open_ticket",
    description="Open a support ticket after identity verification.",
    description_bn="পরিচয় যাচাইয়ের পর সহায়তা টিকিট খুলুন।",
    mutating=True,
)
def open_ticket(db: dict[str, Any], args: TicketArgs) -> dict[str, Any]:
    _check_identity(db, args)
    ticket = {
        "ticket_id": _next_id(db, "ticket", "UT-"),
        "customer_id": args.customer_id,
        "subject": args.subject,
        "details": args.details,
        "status": "open",
        "opened_at": db["meta"]["today"],
    }
    db["tickets"].append(ticket)
    return {"ok": True, "ticket": ticket}


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE"]
