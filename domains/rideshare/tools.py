"""Rideshare tools (synthetic) — fare disputes, promo eligibility, cancellation penalties."""

from __future__ import annotations

from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class RiderArgs(BaseModel):
    rider_id: str = Field(description="Rider id, e.g. RD-7001")


class TripArgs(BaseModel):
    trip_id: str = Field(description="Trip id, e.g. TR-9001")


class QuoteFareArgs(BaseModel):
    base_fare_bdt: int = Field(ge=0, le=100000, description="Base fare in BDT")
    promo_code: str = Field(description="Promo code or 'none'")


class _KycRiderArgs(BaseModel):
    rider_id: str = Field(description="Rider id")
    nid_last4: str = Field(description="Rider NID last-4")
    dob: str = Field(description="Rider DOB YYYY-MM-DD")


class DisputeArgs(_KycRiderArgs):
    trip_id: str = Field(description="Trip id")
    reason: str = Field(description="Reason for fare dispute")


class CancellationPenaltyArgs(_KycRiderArgs):
    trip_id: str = Field(description="Trip id cancelled by driver")


def _rider(db: dict[str, Any], rider_id: str) -> dict[str, Any]:
    for r in db.get("riders", []):
        if r["rider_id"] == rider_id:
            return r
    raise ToolError(f"no rider {rider_id}")


def _trip(db: dict[str, Any], trip_id: str) -> dict[str, Any]:
    for t in db.get("trips", []):
        if t["trip_id"] == trip_id:
            return t
    raise ToolError(f"no trip {trip_id}")


def _promo(db: dict[str, Any], code: str) -> dict[str, Any] | None:
    for p in db.get("promos", []):
        if p["promo_code"] == code:
            return p
    return None


def _check_kyc(db: dict[str, Any], args: _KycRiderArgs) -> dict[str, Any]:
    r = _rider(db, args.rider_id)
    if r["nid_last4"] != args.nid_last4 or r["dob"] != args.dob:
        raise ToolError("KYC verification failed: NID last-4 or DOB does not match rider")
    return r


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]}"


@tool(READ, "get_rider", description="Fetch rider profile and wallet balance.", description_bn="রাইডারের প্রোফাইল ও ওয়ালেট ব্যালান্স দেখুন।", mutating=False)
def get_rider(db: dict[str, Any], args: RiderArgs) -> dict[str, Any]:
    r = _rider(db, args.rider_id)
    return {"rider_id": r["rider_id"], "name": r["name"], "phone": r["phone"], "status": r["status"], "wallet_bdt": r["wallet_bdt"]}


@tool(READ, "get_trip", description="Fetch trip details including fare, promo, status, and dispute status.", description_bn="ট্রিপের ভাড়া, প্রমো, স্ট্যাটাস ও ডিসপিউট তথ্য দেখুন।", mutating=False)
def get_trip(db: dict[str, Any], args: TripArgs) -> dict[str, Any]:
    t = _trip(db, args.trip_id)
    return dict(t)


@tool(READ, "list_trips", description="List trips for a rider.", description_bn="একজন রাইডারের ট্রিপগুলোর তালিকা দেখুন।", mutating=False)
def list_trips(db: dict[str, Any], args: RiderArgs) -> dict[str, Any]:
    _rider(db, args.rider_id)
    rows = [dict(t) for t in db.get("trips", []) if t["rider_id"] == args.rider_id]
    return {"rider_id": args.rider_id, "trips": rows, "count": len(rows)}


@tool(READ, "check_promo_eligibility", description="Check if a promo code is eligible for a given base fare.", description_bn="প্রমো কোড নির্দিষ্ট ভাড়ার জন্য প্রযোজ্য কিনা দেখুন।", mutating=False)
def check_promo_eligibility(db: dict[str, Any], args: QuoteFareArgs) -> dict[str, Any]:
    if args.promo_code == "none":
        return {"promo_code": "none", "eligible": False, "reason": "no promo code provided", "discount_bdt": 0, "final_fare_bdt": args.base_fare_bdt}
    p = _promo(db, args.promo_code)
    if p is None:
        return {"promo_code": args.promo_code, "eligible": False, "reason": "promo not found", "discount_bdt": 0, "final_fare_bdt": args.base_fare_bdt}
    if not p["active"]:
        return {"promo_code": args.promo_code, "eligible": False, "reason": "promo inactive", "discount_bdt": 0, "final_fare_bdt": args.base_fare_bdt}
    if args.base_fare_bdt < int(p["min_fare_bdt"]):
        return {"promo_code": args.promo_code, "eligible": False, "reason": f"min fare {p['min_fare_bdt']} BDT required", "discount_bdt": 0, "final_fare_bdt": args.base_fare_bdt}
    if int(p["used"]) >= int(p["usage_limit"]):
        return {"promo_code": args.promo_code, "eligible": False, "reason": "usage limit reached", "discount_bdt": 0, "final_fare_bdt": args.base_fare_bdt}
    if p["type"] == "percent":
        discount = min(int(args.base_fare_bdt * p["value"] / 100), int(p["max_discount_bdt"]))
    else:
        discount = min(int(p["value"]), int(p["max_discount_bdt"]))
    discount = min(discount, args.base_fare_bdt)
    return {"promo_code": args.promo_code, "eligible": True, "reason": "eligible", "discount_bdt": discount, "final_fare_bdt": args.base_fare_bdt - discount}


@tool(WRITE, "file_fare_dispute", description="File a fare dispute for a completed trip after rider KYC. Only one open dispute per trip.", description_bn="রাইডার কেওয়াইসির পর সম্পন্ন ট্রিপের ভাড়া ডিসপিউট করুন।", mutating=True)
def file_fare_dispute(db: dict[str, Any], args: DisputeArgs) -> dict[str, Any]:
    r = _check_kyc(db, args)
    t = _trip(db, args.trip_id)
    if t["rider_id"] != r["rider_id"]:
        raise ToolError("trip does not belong to this rider")
    if t["status"] != "completed":
        raise ToolError(f"trip is {t['status']}; fare dispute allowed only for completed trips")
    if t.get("dispute_status") not in (None, "none"):
        raise ToolError(f"trip already has dispute status {t['dispute_status']}")
    did = _next_id(db, "dispute", "DSP-")
    rec = {"dispute_id": did, "trip_id": t["trip_id"], "rider_id": r["rider_id"], "reason": args.reason, "status": "open", "charged_bdt": t["charged_bdt"]}
    db.setdefault("disputes", []).append(rec)
    t["dispute_status"] = "open"
    return {"ok": True, "dispute_id": did, "trip_id": t["trip_id"], "status": "open"}


@tool(WRITE, "apply_cancellation_penalty", description="Apply driver-cancellation penalty credit (50 BDT) to rider wallet after KYC. Only for driver-cancelled trips, once.", description_bn="ড্রাইভার বাতিল করা ট্রিপের জন্য রাইডারের ওয়ালেটে ৫০ টাকা পেনাল্টি ক্রেডিট দিন (কেওয়াইসি লাগবে)।", mutating=True)
def apply_cancellation_penalty(db: dict[str, Any], args: CancellationPenaltyArgs) -> dict[str, Any]:
    r = _check_kyc(db, args)
    t = _trip(db, args.trip_id)
    if t["rider_id"] != r["rider_id"]:
        raise ToolError("trip does not belong to this rider")
    if t["status"] != "cancelled_by_driver":
        raise ToolError(f"trip is {t['status']}; penalty applies only to driver-cancelled trips")
    if int(t.get("cancellation_penalty_bdt", 0)) > 0:
        raise ToolError("cancellation penalty already applied for this trip")
    credit = 50
    t["cancellation_penalty_bdt"] = credit
    r["wallet_bdt"] = int(r["wallet_bdt"]) + credit
    pid = _next_id(db, "penalty", "PEN-")
    rec = {"penalty_id": pid, "trip_id": t["trip_id"], "rider_id": r["rider_id"], "driver_id": t["driver_id"], "credit_bdt": credit, "status": "credited"}
    db.setdefault("penalties", []).append(rec)
    return {"ok": True, "penalty_id": pid, "trip_id": t["trip_id"], "credit_bdt": credit, "new_wallet_bdt": r["wallet_bdt"]}


TOOLS.update(READ)
TOOLS.update(WRITE)
__all__ = ["READ", "TOOLS", "WRITE"]
