"""Megh Telecom tools — deterministic, pure-Python, no network.

Recharges do not require identity (anyone can top up a number), but every
SIM-level change, bill payment, plan change and roaming request verifies the
subscriber's NID last-4 and date of birth.  All numbers and bills are
synthetic; see ``policy.en.md``.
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
class NoArgs(BaseModel):
    """No arguments."""


class MsisdnArgs(BaseModel):
    msisdn: str = Field(description="11-digit mobile number, e.g. 01910000101")


class BillArgs(BaseModel):
    bill_id: str = Field(description="Bill id, e.g. B-7001")


class VerifyArgs(BaseModel):
    msisdn: str = Field(description="11-digit mobile number")
    nid_last4: str = Field(description="Last 4 digits of the NID")
    dob: str = Field(description="Date of birth, YYYY-MM-DD")


class RechargeArgs(BaseModel):
    msisdn: str = Field(description="11-digit mobile number")
    amount: int = Field(ge=10, le=5000, description="Recharge amount in BDT")
    method: Literal["Shapla Pay", "card", "cash"] = Field(description="Payment method")


class BuyPackArgs(BaseModel):
    msisdn: str = Field(description="11-digit mobile number")
    pack_code: str = Field(description="Pack code, e.g. PK-COMBO-3GB")


class _IdentityArgs(BaseModel):
    msisdn: str = Field(description="11-digit mobile number")
    nid_last4: str = Field(description="Last 4 digits of the NID")
    dob: str = Field(description="Date of birth, YYYY-MM-DD")


class PayBillArgs(_IdentityArgs):
    bill_id: str = Field(description="Bill id")
    amount: int = Field(ge=1, description="Exact bill amount in BDT")
    method: Literal["Shapla Pay", "card"] = Field(description="Payment method")


class ChangePlanArgs(_IdentityArgs):
    plan_code: str = Field(description="New plan code, e.g. PLN-PRE-PLUS")


class ReplaceSimArgs(_IdentityArgs):
    reason: Literal["lost", "stolen", "damaged"] = Field(description="Replacement reason")
    gd_number: str = Field(default="", description="General diary number (required for lost/stolen)")


class EnableRoamingArgs(_IdentityArgs):
    pass


class BlockSimArgs(_IdentityArgs):
    pass


class TicketArgs(_IdentityArgs):
    subject: str = Field(description="Short ticket subject")
    details: str = Field(default="", description="Optional details")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _subscriber(db: dict[str, Any], msisdn: str) -> dict[str, Any]:
    for sub in db["subscribers"]:
        if sub["msisdn"] == msisdn:
            return sub
    raise ToolError(f"no Megh Telecom subscriber {msisdn}")


def _check_identity(db: dict[str, Any], args: _IdentityArgs) -> dict[str, Any]:
    sub = _subscriber(db, args.msisdn)
    if sub["nid_last4"] != args.nid_last4 or sub["dob"] != args.dob:
        raise ToolError("identity check failed: NID last-4 or date of birth does not match")
    return sub


def _bill(db: dict[str, Any], bill_id: str) -> dict[str, Any]:
    for bill in db["bills"]:
        if bill["bill_id"] == bill_id:
            return bill
    raise ToolError(f"no bill {bill_id}")


def _plan(db: dict[str, Any], plan_code: str) -> dict[str, Any]:
    for plan in db["plans"]:
        if plan["plan_code"] == plan_code:
            return plan
    raise ToolError(f"no plan {plan_code}")


def _pack(db: dict[str, Any], pack_code: str) -> dict[str, Any]:
    for pack in db["packs"]:
        if pack["pack_code"] == pack_code:
            return pack
    raise ToolError(f"no pack {pack_code}")


def _next_id(db: dict[str, Any], key: str, prefix: str, width: int = 4) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]:0{width}d}"


def _today(db: dict[str, Any]) -> date:
    return date.fromisoformat(db["meta"]["today"])


def _overdue_bills(db: dict[str, Any], msisdn: str) -> list[dict[str, Any]]:
    today = _today(db)
    return [
        bill
        for bill in db["bills"]
        if bill["msisdn"] == msisdn
        and bill["status"] == "unpaid"
        and date.fromisoformat(bill["due_date"]) < today
    ]


# --------------------------------------------------------------------------- #
# Read tools
# --------------------------------------------------------------------------- #
@tool(
    READ,
    "get_subscriber",
    description="Fetch a subscriber profile: plan, status, allowances, roaming and SIM type.",
    description_bn="গ্রাহকের প্রোফাইল: প্ল্যান, অবস্থা, ব্যালান্স, রোমিং ও সিমের ধরন।",
    mutating=False,
)
def get_subscriber(db: dict[str, Any], args: MsisdnArgs) -> dict[str, Any]:
    sub = _subscriber(db, args.msisdn)
    return {
        "msisdn": sub["msisdn"],
        "name": sub["name"],
        "plan_code": sub["plan_code"],
        "status": sub["status"],
        "balance": sub["balance"],
        "data_mb": sub["data_mb"],
        "minutes": sub["minutes"],
        "sms": sub["sms"],
        "roaming_enabled": sub["roaming_enabled"],
        "sim_type": sub["sim_type"],
        "activated": sub["activated"],
    }


@tool(
    READ,
    "get_balance",
    description="Get airtime balance plus remaining data, minutes and SMS.",
    description_bn="ব্যালেন্স এবং অবশিষ্ট ডেটা, মিনিট ও এসএমএস দেখান।",
    mutating=False,
)
def get_balance(db: dict[str, Any], args: MsisdnArgs) -> dict[str, Any]:
    sub = _subscriber(db, args.msisdn)
    return {
        "msisdn": sub["msisdn"],
        "balance": sub["balance"],
        "data_mb": sub["data_mb"],
        "minutes": sub["minutes"],
        "sms": sub["sms"],
        "currency": "BDT",
    }


@tool(
    READ,
    "list_plans",
    description="List all available prepaid and postpaid plans with prices and allowances.",
    description_bn="সব প্রিপেইড ও পোস্টপেইড প্ল্যানের দাম ও সুবিধার তালিকা।",
    mutating=False,
)
def list_plans(db: dict[str, Any], args: NoArgs) -> dict[str, Any]:
    return {"plans": [dict(p) for p in db["plans"]]}


@tool(
    READ,
    "list_packs",
    description="List all data, minute, SMS, combo and roaming packs.",
    description_bn="সব ডেটা, মিনিট, এসএমএস, কম্বো ও রোমিং প্যাকের তালিকা।",
    mutating=False,
)
def list_packs(db: dict[str, Any], args: NoArgs) -> dict[str, Any]:
    return {"packs": [dict(p) for p in db["packs"]]}


@tool(
    READ,
    "get_bill",
    description="Fetch one bill: month, amount, due date, status and payment method.",
    description_bn="একটি বিল দেখান: মাস, টাকা, শেষ তারিখ, অবস্থা ও পেমেন্ট মাধ্যম।",
    mutating=False,
)
def get_bill(db: dict[str, Any], args: BillArgs) -> dict[str, Any]:
    return dict(_bill(db, args.bill_id))


@tool(
    READ,
    "list_bills",
    description="List a subscriber's bills, newest month first.",
    description_bn="গ্রাহকের বিলের তালিকা নতুন মাস আগে।",
    mutating=False,
)
def list_bills(db: dict[str, Any], args: MsisdnArgs) -> dict[str, Any]:
    _subscriber(db, args.msisdn)
    hits = [b for b in db["bills"] if b["msisdn"] == args.msisdn]
    hits.sort(key=lambda b: b["month"], reverse=True)
    return {"msisdn": args.msisdn, "bills": hits, "count": len(hits)}


@tool(
    READ,
    "check_roaming",
    description="Check roaming status, the deposit amount and any overdue bills.",
    description_bn="রোমিং অবস্থা, জমার পরিমাণ ও বকেয়া বিল দেখুন।",
    mutating=False,
)
def check_roaming(db: dict[str, Any], args: MsisdnArgs) -> dict[str, Any]:
    sub = _subscriber(db, args.msisdn)
    overdue = _overdue_bills(db, args.msisdn)
    return {
        "msisdn": args.msisdn,
        "roaming_enabled": sub["roaming_enabled"],
        "deposit": db["fee_schedule"]["roaming_deposit"],
        "overdue_bills": [b["bill_id"] for b in overdue],
        "eligible": not overdue and sub["status"] == "active",
    }


@tool(
    READ,
    "list_recharges",
    description="List a subscriber's recent recharges.",
    description_bn="গ্রাহকের সাম্প্রতিক রিচার্জের তালিকা।",
    mutating=False,
)
def list_recharges(db: dict[str, Any], args: MsisdnArgs) -> dict[str, Any]:
    _subscriber(db, args.msisdn)
    hits = [r for r in db["recharges"] if r["msisdn"] == args.msisdn]
    hits.sort(key=lambda r: r["at"], reverse=True)
    return {"msisdn": args.msisdn, "recharges": hits, "count": len(hits)}


@tool(
    READ,
    "verify_identity",
    description="Check NID last-4 and date of birth against the subscriber record (read-only).",
    description_bn="গ্রাহক রেকর্ডের সাথে NID শেষ ৪ অঙ্ক ও জন্মতারিখ মিলিয়ে দেখুন (শুধু পড়া)।",
    mutating=False,
)
def verify_identity(db: dict[str, Any], args: VerifyArgs) -> dict[str, Any]:
    sub = _subscriber(db, args.msisdn)
    ok = sub["nid_last4"] == args.nid_last4 and sub["dob"] == args.dob
    return {"msisdn": args.msisdn, "verified": ok}


# --------------------------------------------------------------------------- #
# Write tools
# --------------------------------------------------------------------------- #
@tool(
    WRITE,
    "recharge",
    description=(
        "Recharge airtime (10–5,000 BDT). No identity needed; a suspended prepaid number "
        "reactivates once its balance reaches 50 BDT."
    ),
    description_bn=(
        "রিচার্জ করুন (১০–৫,০০০৳)। পরিচয় লাগে না; স্থগিত প্রিপেইড নম্বরের ব্যালেন্স ৫০৳ "
        "হলে আবার সক্রিয় হয়।"
    ),
    mutating=True,
)
def recharge(db: dict[str, Any], args: RechargeArgs) -> dict[str, Any]:
    sub = _subscriber(db, args.msisdn)
    schedule = db["fee_schedule"]
    if args.amount < schedule["recharge_min"] or args.amount > schedule["recharge_max"]:
        raise ToolError(
            f"recharge must be between {schedule['recharge_min']} and "
            f"{schedule['recharge_max']} BDT"
        )
    if sub["status"] == "blocked":
        raise ToolError("this SIM is blocked; visit a Megh service point with your NID")
    sub["balance"] += args.amount
    if sub["status"] == "suspended" and sub["balance"] >= 50:
        sub["status"] = "active"
    record = {
        "recharge_id": _next_id(db, "recharge", "R-"),
        "msisdn": args.msisdn,
        "amount": args.amount,
        "method": args.method,
        "at": db["meta"]["today"],
    }
    db["recharges"].append(record)
    return {
        "ok": True,
        "recharge_id": record["recharge_id"],
        "new_balance": sub["balance"],
        "status": sub["status"],
        "recharge": record,
    }


@tool(
    WRITE,
    "buy_pack",
    description=(
        "Buy a data/minute/SMS/combo/roaming pack from airtime. Requires an active number, "
        "enough balance, and roaming enabled for roaming-only packs."
    ),
    description_bn=(
        "ব্যালেন্স থেকে ডেটা/মিনিট/এসএমএস/কম্বো/রোমিং প্যাক কিনুন। সক্রিয় নম্বর, যথেষ্ট "
        "ব্যালেন্স এবং রোমিং প্যাকের জন্য রোমিং চালু থাকা লাগে।"
    ),
    mutating=True,
)
def buy_pack(db: dict[str, Any], args: BuyPackArgs) -> dict[str, Any]:
    sub = _subscriber(db, args.msisdn)
    if sub["status"] != "active":
        raise ToolError(f"number is {sub['status']}; only active numbers can buy packs")
    pack = _pack(db, args.pack_code)
    if pack["roaming_only"] and not sub["roaming_enabled"]:
        raise ToolError("roaming is not enabled; enable roaming before buying this pack")
    if sub["balance"] < pack["price"]:
        raise ToolError(
            f"insufficient balance: pack costs {pack['price']} BDT, balance is {sub['balance']}"
        )
    sub["balance"] -= pack["price"]
    sub["data_mb"] += pack["data_mb"]
    sub["minutes"] += pack["minutes"]
    sub["sms"] += pack["sms"]
    purchase = {
        "msisdn": args.msisdn,
        "pack_code": pack["pack_code"],
        "price": pack["price"],
        "at": db["meta"]["today"],
        "validity_days": pack["validity_days"],
    }
    db.setdefault("pack_purchases", []).append(purchase)
    return {
        "ok": True,
        "pack": pack,
        "purchase": purchase,
        "new_balance": sub["balance"],
        "data_mb": sub["data_mb"],
        "minutes": sub["minutes"],
        "sms": sub["sms"],
    }


@tool(
    WRITE,
    "pay_bill",
    description=(
        "Pay a postpaid bill in full (exact amount) by Shapla Pay or card after identity "
        "verification. Partial payments are not accepted."
    ),
    description_bn=(
        "পরিচয় যাচাইয়ের পর Shapla Pay বা কার্ডে পোস্টপেইড বিল সম্পূর্ণ (সঠিক পরিমাণ) পরিশোধ "
        "করুন। আংশিক পেমেন্ট গ্রহণযোগ্য নয়।"
    ),
    mutating=True,
)
def pay_bill(db: dict[str, Any], args: PayBillArgs) -> dict[str, Any]:
    sub = _check_identity(db, args)
    bill = _bill(db, args.bill_id)
    if bill["msisdn"] != sub["msisdn"]:
        raise ToolError("bill does not belong to this number")
    if bill["status"] != "unpaid":
        raise ToolError(f"bill is already {bill['status']}")
    if args.amount != bill["amount"]:
        raise ToolError(f"bill must be paid in full: exact amount is {bill['amount']} BDT")
    bill["status"] = "paid"
    bill["paid_at"] = db["meta"]["today"]
    bill["method"] = args.method
    return {"ok": True, "bill": bill, "paid": bill["amount"], "method": args.method}


@tool(
    WRITE,
    "change_plan",
    description="Change a subscriber's plan; the new plan starts next billing cycle.",
    description_bn="গ্রাহকের প্ল্যান বদলান; নতুন প্ল্যান পরবর্তী বিলিং চক্রে শুরু হয়।",
    mutating=True,
)
def change_plan(db: dict[str, Any], args: ChangePlanArgs) -> dict[str, Any]:
    sub = _check_identity(db, args)
    if sub["status"] != "active":
        raise ToolError(f"number is {sub['status']}; only active numbers can change plan")
    plan = _plan(db, args.plan_code)
    if plan["plan_code"] == sub["plan_code"]:
        raise ToolError("this is already the subscriber's current plan")
    old = sub["plan_code"]
    sub["plan_code"] = plan["plan_code"]
    return {
        "ok": True,
        "old_plan": old,
        "plan": plan,
        "effective": "next billing cycle",
    }


@tool(
    WRITE,
    "replace_sim",
    description=(
        "Replace a SIM (lost/stolen/damaged) for a 200 BDT fee. Lost and stolen cases "
        "require a general diary (GD) number; damaged cases do not."
    ),
    description_bn=(
        "২০০৳ ফিতে সিম বদলান (হারানো/চুরি/নষ্ট)। হারানো ও চুরির ক্ষেত্রে জিডি নম্বর লাগে; "
        "নষ্টের ক্ষেত্রে লাগে না।"
    ),
    mutating=True,
)
def replace_sim(db: dict[str, Any], args: ReplaceSimArgs) -> dict[str, Any]:
    sub = _check_identity(db, args)
    schedule = db["fee_schedule"]
    if args.reason in schedule["gd_reasons"] and not args.gd_number.strip():
        raise ToolError(
            f"a general diary (GD) number is required for a {args.reason} SIM replacement"
        )
    fee = schedule["sim_replacement_fee"]
    if sub["balance"] < fee:
        raise ToolError(f"insufficient balance for the {fee} BDT replacement fee")
    sub["balance"] -= fee
    sub["status"] = "active"
    sub["sim_type"] = "physical"
    new_sim = _next_id(db, "replacement", "SIM-")
    record = {
        "replacement_id": new_sim,
        "msisdn": args.msisdn,
        "reason": args.reason,
        "gd_number": args.gd_number,
        "fee": fee,
        "at": db["meta"]["today"],
        "status": "issued",
    }
    db["replacements"].append(record)
    return {
        "ok": True,
        "replacement": record,
        "new_sim_id": new_sim,
        "fee": fee,
        "new_balance": sub["balance"],
    }


@tool(
    WRITE,
    "enable_roaming",
    description=(
        "Enable international roaming after a 5,000 BDT deposit from airtime. Refused if "
        "the subscriber has an overdue bill or insufficient balance."
    ),
    description_bn=(
        "ব্যালেন্স থেকে ৫,০০০৳ জমা দিয়ে আন্তর্জাতিক রোমিং চালু করুন। বকেয়া বিল বা "
        "অপর্যাপ্ত ব্যালেন্স থাকলে প্রত্যাখ্যান হয়।"
    ),
    mutating=True,
)
def enable_roaming(db: dict[str, Any], args: EnableRoamingArgs) -> dict[str, Any]:
    sub = _check_identity(db, args)
    if sub["status"] != "active":
        raise ToolError(f"number is {sub['status']}; roaming needs an active number")
    if sub["roaming_enabled"]:
        raise ToolError("roaming is already enabled")
    overdue = _overdue_bills(db, args.msisdn)
    if overdue:
        raise ToolError(
            "roaming blocked: clear overdue bill(s) first: "
            + ", ".join(b["bill_id"] for b in overdue)
        )
    deposit = db["fee_schedule"]["roaming_deposit"]
    if sub["balance"] < deposit:
        raise ToolError(
            f"roaming deposit is {deposit} BDT but balance is {sub['balance']} BDT"
        )
    sub["balance"] -= deposit
    sub["roaming_enabled"] = True
    return {
        "ok": True,
        "roaming_enabled": True,
        "deposit": deposit,
        "new_balance": sub["balance"],
    }


@tool(
    WRITE,
    "block_sim",
    description="Block a SIM immediately (lost or stolen phone). Identity required.",
    description_bn="সিম সাথে সাথে ব্লক করুন (ফোন হারানো বা চুরি)। পরিচয় লাগবে।",
    mutating=True,
)
def block_sim(db: dict[str, Any], args: BlockSimArgs) -> dict[str, Any]:
    sub = _check_identity(db, args)
    if sub["status"] == "blocked":
        raise ToolError("SIM is already blocked")
    sub["status"] = "blocked"
    return {"ok": True, "msisdn": sub["msisdn"], "status": sub["status"]}


@tool(
    WRITE,
    "open_ticket",
    description="Open a support ticket for a subscriber and return the ticket id.",
    description_bn="গ্রাহকের জন্য সাপোর্ট টিকিট খুলুন এবং টিকিট আইডি দিন।",
    mutating=True,
)
def open_ticket(db: dict[str, Any], args: TicketArgs) -> dict[str, Any]:
    sub = _check_identity(db, args)
    if not args.subject.strip():
        raise ToolError("ticket subject is required")
    ticket = {
        "ticket_id": _next_id(db, "ticket", "T-"),
        "msisdn": sub["msisdn"],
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
