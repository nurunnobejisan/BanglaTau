"""DESCO/WASA utility_bill tools — deterministic, pure-Python, no network.

Postpaid utility billing support:
* Billing account and bill lookup (`get_billing_account`, `list_bills`, `get_bill`)
* Meter reading history (`list_meter_readings`)
* Meter reading recording (`record_meter_reading`) with deterministic bill generation
* Late-fee waiver (`apply_late_fee_waiver`) for overdue bills after KYC verification

Every mutating action verifies account-holder KYC (`nid_last4` + `dob`).
"""

from __future__ import annotations

from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class AccountArgs(BaseModel):
    account_no: str = Field(description="Billing account number, e.g. UB-3001")


class BillArgs(BaseModel):
    account_no: str = Field(description="Billing account number, e.g. UB-3001")
    bill_id: str = Field(description="Bill id, e.g. BILL-6001")


class _KycAccountArgs(BaseModel):
    account_no: str = Field(description="Billing account number")
    nid_last4: str = Field(description="Account holder's NID last-4")
    dob: str = Field(description="Account holder's date of birth, YYYY-MM-DD")


class RecordMeterReadingArgs(_KycAccountArgs):
    month: str = Field(description="Billing month, YYYY-MM")
    reading_kwh: int = Field(ge=0, le=100000, description="Meter reading in kWh (DESCO) or units")


class LateFeeWaiverArgs(_KycAccountArgs):
    bill_id: str = Field(description="Overdue bill id to waive late fee for")
    reason: str = Field(description="Reason for waiver request")


def _account(db: dict[str, Any], account_no: str) -> dict[str, Any]:
    for a in db.get("billing_accounts", []):
        if a["account_no"] == account_no:
            return a
    raise ToolError(f"no billing account {account_no}")


def _check_account_kyc(db: dict[str, Any], args: _KycAccountArgs) -> dict[str, Any]:
    a = _account(db, args.account_no)
    if a["nid_last4"] != args.nid_last4 or a["dob"] != args.dob:
        raise ToolError("KYC verification failed: NID last-4 or DOB does not match account holder")
    return a


def _bill(db: dict[str, Any], account_no: str, bill_id: str) -> dict[str, Any]:
    for b in db.get("bills", []):
        if b["bill_id"] == bill_id and b["account_no"] == account_no:
            return b
    raise ToolError(f"no bill {bill_id} for account {account_no}")


def compute_desco_bill(units_kwh: int) -> dict[str, int]:
    """Residential progressive slab bill: 1-75 @ 5 BDT, 76-200 @ 7 BDT, 201+ @ 10 BDT + 42 demand."""
    rem = units_kwh
    s1 = min(rem, 75)
    rem -= s1
    s2 = min(rem, 125)
    rem -= s2
    s3 = rem
    energy_charge = s1 * 5 + s2 * 7 + s3 * 10
    demand_charge = 42
    return {
        "units_kwh": units_kwh,
        "energy_charge": energy_charge,
        "demand_charge": demand_charge,
        "total_estimated_bdt": energy_charge + demand_charge,
    }


def compute_wasa_bill(units: int) -> int:
    """WASA flat 50 BDT/unit, minimum 300 BDT (0 reading still minimum)."""
    if units <= 0:
        return 300
    return max(300, units * 50)


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]}"


@tool(
    READ,
    "get_billing_account",
    description="Fetch a DESCO/WASA postpaid billing account (holder, provider, meter, status).",
    description_bn="ডেসকো/ওয়াসা পোস্টপেইড বিলিং অ্যাকাউন্টের তথ্য দেখুন।",
    mutating=False,
)
def get_billing_account(db: dict[str, Any], args: AccountArgs) -> dict[str, Any]:
    a = _account(db, args.account_no)
    return {
        "account_no": a["account_no"],
        "provider": a["provider"],
        "holder_name": a["holder_name"],
        "phone": a["phone"],
        "meter_no": a["meter_no"],
        "division": a["division"],
        "status": a["status"],
        "address": a["address"],
    }


@tool(
    READ,
    "list_bills",
    description="List bills for a DESCO/WASA billing account (amount, late fee, status, due date).",
    description_bn="একটি বিলিং অ্যাকাউন্টের বিলগুলোর তালিকা দেখুন।",
    mutating=False,
)
def list_bills(db: dict[str, Any], args: AccountArgs) -> dict[str, Any]:
    _account(db, args.account_no)
    rows = [dict(b) for b in db.get("bills", []) if b["account_no"] == args.account_no]
    return {"account_no": args.account_no, "bills": rows, "count": len(rows)}


@tool(
    READ,
    "get_bill",
    description="Fetch a single DESCO/WASA bill by account and bill id.",
    description_bn="অ্যাকাউন্ট ও বিল আইডি দিয়ে একটি বিল দেখুন।",
    mutating=False,
)
def get_bill(db: dict[str, Any], args: BillArgs) -> dict[str, Any]:
    _account(db, args.account_no)
    b = _bill(db, args.account_no, args.bill_id)
    return dict(b)


@tool(
    READ,
    "list_meter_readings",
    description="List recorded meter readings for a billing account.",
    description_bn="একটি বিলিং অ্যাকাউন্টের মিটার রিডিংগুলোর তালিকা দেখুন।",
    mutating=False,
)
def list_meter_readings(db: dict[str, Any], args: AccountArgs) -> dict[str, Any]:
    _account(db, args.account_no)
    rows = [dict(r) for r in db.get("meter_readings", []) if r["account_no"] == args.account_no]
    return {"account_no": args.account_no, "readings": rows, "count": len(rows)}


@tool(
    WRITE,
    "record_meter_reading",
    description=(
        "Record a DESCO/WASA meter reading for a billing month after KYC. "
        "Creates a deterministic due bill for that month (no duplicate month)."
    ),
    description_bn="কেওয়াইসি যাচাইয়ের পর মিটার রিডিং রেকর্ড করুন এবং ওই মাসের বিল তৈরি করুন।",
    mutating=True,
)
def record_meter_reading(db: dict[str, Any], args: RecordMeterReadingArgs) -> dict[str, Any]:
    a = _check_account_kyc(db, args)
    if a["status"] != "active":
        raise ToolError(f"account is {a['status']}; cannot record reading")
    for b in db.get("bills", []):
        if b["account_no"] == a["account_no"] and b["month"] == args.month:
            raise ToolError(f"bill for {args.month} already exists for {a['account_no']}")
    if a["provider"] == "DESCO":
        amount = compute_desco_bill(args.reading_kwh)["total_estimated_bdt"]
    else:
        amount = compute_wasa_bill(args.reading_kwh)
    rid = _next_id(db, "reading", "RD-")
    bid = _next_id(db, "bill", "BILL-")
    reading = {
        "reading_id": rid,
        "account_no": a["account_no"],
        "meter_no": a["meter_no"],
        "month": args.month,
        "reading_kwh": args.reading_kwh,
        "recorded_by": "agent",
    }
    db.setdefault("meter_readings", []).append(reading)
    year, mon = args.month.split("-")
    y = int(year)
    m = int(mon) + 1
    if m == 13:
        m = 1
        y += 1
    due_date = f"{y:04d}-{m:02d}-10"
    bill = {
        "bill_id": bid,
        "account_no": a["account_no"],
        "provider": a["provider"],
        "month": args.month,
        "meter_reading_kwh": args.reading_kwh,
        "amount_bdt": amount,
        "late_fee_bdt": 0,
        "total_bdt": amount,
        "status": "due",
        "due_date": due_date,
        "paid_at": None,
        "late_fee_waived": False,
    }
    db.setdefault("bills", []).append(bill)
    return {
        "ok": True,
        "reading_id": rid,
        "bill_id": bid,
        "account_no": a["account_no"],
        "month": args.month,
        "reading_kwh": args.reading_kwh,
        "amount_bdt": amount,
        "due_date": due_date,
    }


@tool(
    WRITE,
    "apply_late_fee_waiver",
    description=(
        "Waive late fee on an overdue DESCO/WASA bill after KYC. "
        "Only allowed when bill is overdue, has late_fee_bdt > 0, and not already waived."
    ),
    description_bn="কেওয়াইসি যাচাইয়ের পর ওভারডিউ বিলের লেট ফি মওকুফ করুন (শুধু ওভারডিউ ও লেট ফি থাকলে)।",
    mutating=True,
)
def apply_late_fee_waiver(db: dict[str, Any], args: LateFeeWaiverArgs) -> dict[str, Any]:
    a = _check_account_kyc(db, args)
    b = _bill(db, a["account_no"], args.bill_id)
    if b["status"] != "overdue":
        raise ToolError(f"bill {b['bill_id']} is {b['status']}; waiver allowed only for overdue bills")
    if int(b["late_fee_bdt"]) <= 0:
        raise ToolError("bill has no late fee to waive")
    if b.get("late_fee_waived"):
        raise ToolError("late fee already waived for this bill")
    waived = int(b["late_fee_bdt"])
    b["late_fee_bdt"] = 0
    b["total_bdt"] = int(b["amount_bdt"])
    b["late_fee_waived"] = True
    wid = _next_id(db, "waiver", "WVR-")
    rec = {
        "waiver_id": wid,
        "account_no": a["account_no"],
        "bill_id": b["bill_id"],
        "waived_bdt": waived,
        "reason": args.reason,
        "status": "approved",
    }
    db.setdefault("waivers", []).append(rec)
    return {
        "ok": True,
        "waiver_id": wid,
        "bill_id": b["bill_id"],
        "waived_bdt": waived,
        "new_total_bdt": b["total_bdt"],
    }


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE", "compute_desco_bill", "compute_wasa_bill"]
