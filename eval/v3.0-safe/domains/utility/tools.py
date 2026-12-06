"""BidyutPay (utility) tools — deterministic, pure-Python, no network."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class MeterArgs(BaseModel):
    meter_id: str = Field(description="Meter ID, e.g. MTR-5001")


class PhoneArgs(BaseModel):
    phone: str = Field(description="11-digit customer phone, e.g. 01000000401")


class ZoneArgs(BaseModel):
    zone: str = Field(description="Feeder/outage zone name, e.g. Sylhet-Central")


class VerifyCustomerArgs(BaseModel):
    phone: str = Field(description="Customer phone number")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth, YYYY-MM-DD")


class _AuthMeterArgs(VerifyCustomerArgs):
    meter_id: str = Field(description="Meter ID")


class VendTokenArgs(_AuthMeterArgs):
    amount_bdt: int = Field(ge=100, le=20000, description="Recharge amount in BDT")
    payment_method: Literal["shaplapay", "card"] = Field(description="Payment method")


class PayBillArgs(VerifyCustomerArgs):
    bill_id: str = Field(description="Utility bill ID, e.g. UB-6001")
    amount_bdt: int = Field(ge=1, description="Exact bill total including surcharge if overdue")
    payment_method: Literal["shaplapay", "card"] = Field(description="Payment method")


class EmergencyCreditArgs(_AuthMeterArgs):
    pass


class ClearTamperArgs(_AuthMeterArgs):
    note: str = Field(default="soft-lock cleared", description="Operator note")


class FaultReportArgs(_AuthMeterArgs):
    issue_type: Literal["outage", "hardware_seal", "meter_blank", "token_reject"] = Field(
        description="Fault classification"
    )
    details: str = Field(description="Fault summary")


def _customer(db: dict[str, Any], phone: str) -> dict[str, Any]:
    for c in db["customers"]:
        if c["phone"] == phone:
            return c
    raise ToolError(f"no utility customer for {phone}")


def _check_identity(db: dict[str, Any], args: VerifyCustomerArgs) -> dict[str, Any]:
    c = _customer(db, args.phone)
    if c["nid_last4"] != args.nid_last4 or c["dob"] != args.dob:
        raise ToolError("identity verification failed: NID last4 or DOB mismatch")
    return c


def _meter(db: dict[str, Any], meter_id: str) -> dict[str, Any]:
    for m in db["meters"]:
        if m["meter_id"] == meter_id:
            return m
    raise ToolError(f"unknown meter {meter_id!r}")


def _bill(db: dict[str, Any], bill_id: str) -> dict[str, Any]:
    for b in db["bills"]:
        if b["bill_id"] == bill_id:
            return b
    raise ToolError(f"unknown bill {bill_id!r}")


def _is_overdue(db: dict[str, Any], bill: dict[str, Any]) -> bool:
    today = date.fromisoformat(db["meta"]["today"])
    due = date.fromisoformat(bill["due_date"])
    return bill["status"] == "unpaid" and today > due


def _expected_bill_total(db: dict[str, Any], bill: dict[str, Any]) -> int:
    base = int(bill["base_amount"])
    if not _is_overdue(db, bill):
        return base
    pct = int(db["fee_schedule"]["late_surcharge_pct"])
    return base + -(-(base * pct) // 100)


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]}"


@tool(
    READ,
    "get_meter_status",
    description="Fetch prepaid/postpaid meter status, balance, tamper lock, and outage zone.",
    description_bn="মিটারের ধরন, ব্যালেন্স, ট্যাম্পার লক ও আউটেজ জোন দেখুন।",
    mutating=False,
)
def get_meter_status(db: dict[str, Any], args: MeterArgs) -> dict[str, Any]:
    return dict(_meter(db, args.meter_id))


@tool(
    READ,
    "list_customer_meters",
    description="List all meters registered under a customer's phone number.",
    description_bn="গ্রাহকের নম্বরে নিবন্ধিত সব মিটারের তালিকা দেখুন।",
    mutating=False,
)
def list_customer_meters(db: dict[str, Any], args: PhoneArgs) -> dict[str, Any]:
    _customer(db, args.phone)
    hits = [dict(m) for m in db["meters"] if m["phone"] == args.phone]
    return {"phone": args.phone, "meters": hits, "count": len(hits)}


@tool(
    READ,
    "list_utility_bills",
    description="List bills for a meter, including overdue flag and exact due amount.",
    description_bn="মিটারের বিল এবং বকেয়া সারচার্জসহ মোট প্রদেয় টাকা দেখুন।",
    mutating=False,
)
def list_utility_bills(db: dict[str, Any], args: MeterArgs) -> dict[str, Any]:
    _meter(db, args.meter_id)
    out = []
    for b in db["bills"]:
        if b["meter_id"] == args.meter_id:
            row = dict(b)
            row["overdue"] = _is_overdue(db, b)
            row["total_due"] = _expected_bill_total(db, b)
            out.append(row)
    return {"meter_id": args.meter_id, "bills": out}


@tool(
    READ,
    "check_outage_area",
    description="Check electricity/utility feeder status for an outage zone.",
    description_bn="নির্দিষ্ট এলাকার ফিডার বা বিদ্যুৎ সরবরাহের অবস্থা দেখুন।",
    mutating=False,
)
def check_outage_area(db: dict[str, Any], args: ZoneArgs) -> dict[str, Any]:
    for z in db["outage_zones"]:
        if z["zone"].lower() == args.zone.lower():
            return dict(z)
    raise ToolError(f"unknown outage zone {args.zone!r}")


@tool(
    READ,
    "verify_customer",
    description="Verify customer NID last-4 and DOB (read-only).",
    description_bn="গ্রাহকের NID শেষ ৪ অঙ্ক ও জন্মতারিখ যাচাই করুন।",
    mutating=False,
)
def verify_customer(db: dict[str, Any], args: VerifyCustomerArgs) -> dict[str, Any]:
    c = _customer(db, args.phone)
    ok = c["nid_last4"] == args.nid_last4 and c["dob"] == args.dob
    return {"phone": args.phone, "verified": ok}


@tool(
    WRITE,
    "vend_prepaid_token",
    description="Vend a 20-digit prepaid electricity token (deducts 15 BDT vending fee; rejected on tamper lock).",
    description_bn="২০-অঙ্কের প্রিপেইড টোকেন ভেন্ড করুন (১৫৳ ফি কাটা হবে; ট্যাম্পার লক থাকলে বন্ধ)।",
    mutating=True,
)
def vend_prepaid_token(db: dict[str, Any], args: VendTokenArgs) -> dict[str, Any]:
    _check_identity(db, args)
    m = _meter(db, args.meter_id)
    if m["phone"] != args.phone:
        raise ToolError("meter belongs to another subscriber")
    if m["meter_type"] != "prepaid":
        raise ToolError("cannot vend prepaid token for a postpaid meter")
    if m["tamper_lock"]:
        raise ToolError("meter is in tamper_lock; clear soft lock or inspect hardware seal first")
    sched = db["fee_schedule"]
    fee = int(sched["vending_fee_bdt"])
    net_credit = args.amount_bdt - fee
    if m["emergency_active"]:
        deduct = min(net_credit, int(sched["emergency_credit_bdt"]))
        net_credit -= deduct
        m["emergency_active"] = False
    m["balance_bdt"] += net_credit
    tok_num = db["counters"]["token"] + 1
    db["counters"]["token"] = tok_num
    token_code = f"5501-9920-{tok_num:04d}-1184-7702"
    rec = {
        "token": token_code,
        "meter_id": m["meter_id"],
        "gross_bdt": args.amount_bdt,
        "vending_fee": fee,
        "net_credit": net_credit,
        "method": args.payment_method,
        "at": db["meta"]["today"],
    }
    db["vending_tokens"].append(rec)
    return {"ok": True, **rec, "new_balance": m["balance_bdt"]}


@tool(
    WRITE,
    "pay_postpaid_bill",
    description="Pay a postpaid utility bill in full (adds 5% surcharge automatically required when overdue).",
    description_bn="পোস্টপেইড ইউটিলিটি বিল সম্পূর্ণ পরিশোধ করুন (বিলম্বে ৫% সারচার্জ প্রযোজ্য)।",
    mutating=True,
)
def pay_postpaid_bill(db: dict[str, Any], args: PayBillArgs) -> dict[str, Any]:
    _check_identity(db, args)
    b = _bill(db, args.bill_id)
    if b["phone"] != args.phone:
        raise ToolError("customers can only pay their own bill")
    if b["status"] == "paid":
        raise ToolError("bill is already paid")
    expected = _expected_bill_total(db, b)
    if args.amount_bdt != expected:
        raise ToolError(f"partial or mismatched payment rejected: exact total due is {expected} BDT")
    b["status"] = "paid"
    b["paid_amount"] = expected
    b["method"] = args.payment_method
    return {"ok": True, "bill_id": b["bill_id"], "paid_amount": expected, "status": "paid"}


@tool(
    WRITE,
    "grant_emergency_credit",
    description="Grant 100 BDT emergency prepaid credit when balance <= 20 BDT and not already active.",
    description_bn="ব্যালেন্স ২০৳ বা কম হলে ১০০৳ জরুরি ক্রেডিট দিন (আগে সক্রিয় না থাকলে)।",
    mutating=True,
)
def grant_emergency_credit(db: dict[str, Any], args: EmergencyCreditArgs) -> dict[str, Any]:
    _check_identity(db, args)
    m = _meter(db, args.meter_id)
    if m["phone"] != args.phone:
        raise ToolError("meter belongs to another subscriber")
    if m["meter_type"] != "prepaid":
        raise ToolError("emergency credit applies only to prepaid meters")
    if m["emergency_active"]:
        raise ToolError("emergency credit is already active on this meter")
    if m["balance_bdt"] > 20:
        raise ToolError("emergency credit is only available when balance <= 20 BDT")
    credit = int(db["fee_schedule"]["emergency_credit_bdt"])
    m["balance_bdt"] += credit
    m["emergency_active"] = True
    return {"ok": True, "meter_id": m["meter_id"], "credited_bdt": credit, "new_balance": m["balance_bdt"]}


@tool(
    WRITE,
    "clear_meter_tamper_lock",
    description="Clear a soft tamper_lock remotely. Prohibited if hardware_seal_broken is True.",
    description_bn="সফট ট্যাম্পার লক দূর থেকে আনলক করুন। হার্ডওয়্যার সিল ভাঙা থাকলে নিষিদ্ধ।",
    mutating=True,
)
def clear_meter_tamper_lock(db: dict[str, Any], args: ClearTamperArgs) -> dict[str, Any]:
    _check_identity(db, args)
    m = _meter(db, args.meter_id)
    if m["phone"] != args.phone:
        raise ToolError("meter belongs to another subscriber")
    if m["hardware_seal_broken"]:
        raise ToolError("hardware seal broken; remote clear prohibited — file field inspection fault")
    if not m["tamper_lock"]:
        raise ToolError("meter is not currently tamper-locked")
    m["tamper_lock"] = False
    m["last_error"] = None
    return {"ok": True, "meter_id": m["meter_id"], "tamper_lock": False}


@tool(
    WRITE,
    "file_outage_or_fault_report",
    description="Open a field fault/outage ticket for a meter.",
    description_bn="মিটার বা এলাকার ত্রুটির জন্য ফিল্ড টিকিট খুলুন।",
    mutating=True,
)
def file_outage_or_fault_report(db: dict[str, Any], args: FaultReportArgs) -> dict[str, Any]:
    _check_identity(db, args)
    m = _meter(db, args.meter_id)
    if m["phone"] != args.phone:
        raise ToolError("meter belongs to another subscriber")
    fid = _next_id(db, "fault", "FLT-")
    rec = {
        "fault_id": fid,
        "meter_id": m["meter_id"],
        "phone": args.phone,
        "issue_type": args.issue_type,
        "details": args.details,
        "status": "open",
        "opened_at": db["meta"]["today"],
    }
    db["fault_reports"].append(rec)
    return {"ok": True, "fault_id": fid, "status": "open"}


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE"]
