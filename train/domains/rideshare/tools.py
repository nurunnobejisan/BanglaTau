"""Chaka Ride support tools (train-only OOD domain).

Deterministic and offline.  A trip can only be cancelled before dispatch, and
refunds are only available for completed trips inside the published window.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class RiderArgs(BaseModel):
    rider_id: str = Field(description="Rider id")


class TripArgs(BaseModel):
    trip_id: str = Field(description="Trip id")
    rider_id: str = Field(description="Rider the trip must belong to")


class ListArgs(BaseModel):
    rider_id: str = Field(description="Rider id")
    limit: int = Field(default=5, ge=1, le=20, description="Max trips to return")


class NoArgs(BaseModel):
    """No arguments."""


class IdentityArgs(BaseModel):
    rider_id: str = Field(description="Rider id")
    nid_last4: str = Field(description="Last 4 digits of NID on file")
    dob: str = Field(description="Date of birth on file, YYYY-MM-DD")


class CancelArgs(IdentityArgs):
    trip_id: str = Field(description="Trip to cancel")


class RefundArgs(IdentityArgs):
    trip_id: str = Field(description="Completed trip to refund")


class TicketArgs(IdentityArgs):
    subject: str = Field(description="Short subject")
    details: str = Field(default="", description="Optional details")


def _rider(db: dict[str, Any], rider_id: str) -> dict[str, Any]:
    for rec in db["riders"]:
        if rec["rider_id"] == rider_id:
            return rec
    raise ToolError(f"no Chaka Ride rider {rider_id}")


def _check_identity(db: dict[str, Any], args: IdentityArgs) -> dict[str, Any]:
    rec = _rider(db, args.rider_id)
    if rec["nid_last4"] != args.nid_last4 or rec["dob"] != args.dob:
        raise ToolError("identity check failed: NID last-4 or date of birth does not match")
    if not rec["kyc_verified"]:
        raise ToolError("KYC incomplete; verify your account in the app first")
    return rec


def _trip(db: dict[str, Any], trip_id: str, rider_id: str) -> dict[str, Any]:
    for trip in db["trips"]:
        if trip["trip_id"] == trip_id:
            if trip["rider_id"] != rider_id:
                raise ToolError("that trip belongs to a different rider")
            return trip
    raise ToolError(f"no trip {trip_id}")


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]:04d}"


@tool(
    READ,
    "get_rider",
    description="Fetch a rider's profile, KYC status and wallet balance.",
    description_bn="রাইডারের প্রোফাইল, কেওয়াইসি অবস্থা ও ওয়ালেট ব্যালেন্স দেখান।",
    mutating=False,
)
def get_rider(db: dict[str, Any], args: RiderArgs) -> dict[str, Any]:
    rec = _rider(db, args.rider_id)
    return {k: rec[k] for k in ("rider_id", "name", "kyc_verified", "wallet_balance")}


@tool(
    READ,
    "get_trip",
    description="Fetch one trip; it must belong to the named rider.",
    description_bn="একটি ট্রিপ দেখুন; ট্রিপটি অবশ্যই ওই রাইডারের হতে হবে।",
    mutating=False,
)
def get_trip(db: dict[str, Any], args: TripArgs) -> dict[str, Any]:
    return dict(_trip(db, args.trip_id, args.rider_id))


@tool(
    READ,
    "list_trips",
    description="List a rider's most recent trips.",
    description_bn="রাইডারের সাম্প্রতিক ট্রিপগুলো দেখান।",
    mutating=False,
)
def list_trips(db: dict[str, Any], args: ListArgs) -> dict[str, Any]:
    _rider(db, args.rider_id)
    hits = [t for t in db["trips"] if t["rider_id"] == args.rider_id]
    hits.sort(key=lambda t: t["requested_at"], reverse=True)
    return {"rider_id": args.rider_id, "trips": hits[: args.limit], "count": len(hits)}


@tool(
    READ,
    "get_fare_schedule",
    description="Return cancellation and refund-window rules.",
    description_bn="বাতিল ও ফেরতের সময়সীমার নিয়ম দেখান।",
    mutating=False,
)
def get_fare_schedule(db: dict[str, Any], args: NoArgs) -> dict[str, Any]:
    return dict(db["fee_schedule"])


@tool(
    READ,
    "verify_identity",
    description="Check NID last-4 and DOB against the rider on file.",
    description_bn="নিবন্ধিত রাইডারের সাথে NID শেষ ৪ অঙ্ক ও জন্মতারিখ মিলান।",
    mutating=False,
)
def verify_identity(db: dict[str, Any], args: IdentityArgs) -> dict[str, Any]:
    rec = _rider(db, args.rider_id)
    return {
        "rider_id": args.rider_id,
        "verified": rec["nid_last4"] == args.nid_last4 and rec["dob"] == args.dob,
    }


@tool(
    WRITE,
    "cancel_trip",
    description="Cancel a trip only while it is accepted, before dispatch.",
    description_bn="ডিসপ্যাচের আগে শুধু গৃহীত ট্রিপ বাতিল করুন।",
    mutating=True,
)
def cancel_trip(db: dict[str, Any], args: CancelArgs) -> dict[str, Any]:
    _check_identity(db, args)
    trip = _trip(db, args.trip_id, args.rider_id)
    if trip["status"] != "accepted":
        raise ToolError("a trip can only be cancelled before the driver is dispatched")
    trip["status"] = "cancelled"
    trip["cancelled_at"] = db["meta"]["today"]
    return {
        "ok": True,
        "trip": dict(trip),
        "cancellation_fee": 0,
        "wallet_balance": _rider(db, args.rider_id)["wallet_balance"],
    }


@tool(
    WRITE,
    "request_refund",
    description="Refund a completed trip inside the refund window after KYC.",
    description_bn="কেওয়াইসির পর নির্ধারিত সময়ের মধ্যে সম্পন্ন ট্রিপের টাকা ফেরত দিন।",
    mutating=True,
)
def request_refund(db: dict[str, Any], args: RefundArgs) -> dict[str, Any]:
    rec = _check_identity(db, args)
    trip = _trip(db, args.trip_id, args.rider_id)
    if trip["status"] != "completed":
        raise ToolError("only completed trips are eligible for a refund")
    rules = db["fee_schedule"]
    requested = datetime.fromisoformat(trip["requested_at"]).date()
    today = datetime.fromisoformat(db["meta"]["today"]).date()
    if (today - requested).days > rules["refund_window_days"]:
        raise ToolError("the refund window has closed for this trip")
    amount = max(0, trip["fare"] - rules["support_fee"])
    refund = {
        "refund_id": _next_id(db, "refund", "RF-"),
        "trip_id": args.trip_id,
        "rider_id": args.rider_id,
        "amount": amount,
        "status": "approved",
        "created_at": db["meta"]["today"],
    }
    db["refunds"].append(refund)
    rec["wallet_balance"] += amount
    return {"ok": True, "refund": refund, "new_wallet_balance": rec["wallet_balance"]}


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
        "ticket_id": _next_id(db, "ticket", "CR-"),
        "rider_id": args.rider_id,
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
