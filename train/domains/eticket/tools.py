"""Bornali Ticketing tools (train-only OOD domain).

Deterministic and offline.  Cancellation is only allowed before the published
cut-off, rescheduling carries a fixed fee, and every account-affecting action
requires NID last-4 + DOB verification and completed KYC.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class PassengerArgs(BaseModel):
    passenger_id: str = Field(description="Passenger id")


class BookingArgs(BaseModel):
    booking_id: str = Field(description="Booking id")
    passenger_id: str = Field(description="Passenger the booking must belong to")


class ListArgs(BaseModel):
    passenger_id: str = Field(description="Passenger id")
    limit: int = Field(default=5, ge=1, le=20, description="Max bookings to return")


class JourneyArgs(BaseModel):
    journey_id: str = Field(description="Journey id")


class NoArgs(BaseModel):
    """No arguments."""


class IdentityArgs(BaseModel):
    passenger_id: str = Field(description="Passenger id")
    nid_last4: str = Field(description="Last 4 digits of NID on file")
    dob: str = Field(description="Date of birth on file, YYYY-MM-DD")


class CancelArgs(IdentityArgs):
    booking_id: str = Field(description="Booking to cancel")


class RescheduleArgs(IdentityArgs):
    booking_id: str = Field(description="Booking to move")
    new_journey_id: str = Field(description="Replacement journey id")


class RefundArgs(IdentityArgs):
    booking_id: str = Field(description="Cancelled booking to inspect")


class TicketArgs(IdentityArgs):
    subject: str = Field(description="Short subject")
    details: str = Field(default="", description="Optional details")


def _passenger(db: dict[str, Any], passenger_id: str) -> dict[str, Any]:
    for rec in db["passengers"]:
        if rec["passenger_id"] == passenger_id:
            return rec
    raise ToolError(f"no Bornali passenger {passenger_id}")


def _check_identity(db: dict[str, Any], args: IdentityArgs) -> dict[str, Any]:
    rec = _passenger(db, args.passenger_id)
    if rec["nid_last4"] != args.nid_last4 or rec["dob"] != args.dob:
        raise ToolError("identity check failed: NID last-4 or date of birth does not match")
    if not rec["kyc_verified"]:
        raise ToolError("KYC incomplete; complete it at a Bornali counter first")
    return rec


def _booking(db: dict[str, Any], booking_id: str, passenger_id: str) -> dict[str, Any]:
    for rec in db["bookings"]:
        if rec["booking_id"] == booking_id:
            if rec["passenger_id"] != passenger_id:
                raise ToolError("that booking belongs to a different passenger")
            return rec
    raise ToolError(f"no booking {booking_id}")


def _journey(db: dict[str, Any], journey_id: str) -> dict[str, Any]:
    for rec in db["journeys"]:
        if rec["journey_id"] == journey_id:
            return rec
    raise ToolError(f"no journey {journey_id}")


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]:04d}"


@tool(
    READ,
    "get_passenger",
    description="Fetch a passenger's profile and KYC status.",
    description_bn="যাত্রীর প্রোফাইল ও কেওয়াইসি অবস্থা দেখান।",
    mutating=False,
)
def get_passenger(db: dict[str, Any], args: PassengerArgs) -> dict[str, Any]:
    rec = _passenger(db, args.passenger_id)
    return {k: rec[k] for k in ("passenger_id", "name", "kyc_verified")}


@tool(
    READ,
    "get_booking",
    description="Fetch one booking; it must belong to the named passenger.",
    description_bn="একটি বুকিং দেখুন; বুকিংটি অবশ্যই ওই যাত্রীর হতে হবে।",
    mutating=False,
)
def get_booking(db: dict[str, Any], args: BookingArgs) -> dict[str, Any]:
    return dict(_booking(db, args.booking_id, args.passenger_id))


@tool(
    READ,
    "list_bookings",
    description="List a passenger's most recent bookings.",
    description_bn="যাত্রীর সাম্প্রতিক বুকিংগুলো দেখান।",
    mutating=False,
)
def list_bookings(db: dict[str, Any], args: ListArgs) -> dict[str, Any]:
    _passenger(db, args.passenger_id)
    hits = [b for b in db["bookings"] if b["passenger_id"] == args.passenger_id]
    hits.sort(key=lambda b: b["booked_at"], reverse=True)
    return {"passenger_id": args.passenger_id, "bookings": hits[: args.limit], "count": len(hits)}


@tool(
    READ,
    "get_journey",
    description="Fetch journey route, departure time, fare and seats left.",
    description_bn="যাত্রার রুট, সময়, ভাড়া ও অবশিষ্ট আসন দেখান।",
    mutating=False,
)
def get_journey(db: dict[str, Any], args: JourneyArgs) -> dict[str, Any]:
    return dict(_journey(db, args.journey_id))


@tool(
    READ,
    "get_fee_schedule",
    description="Return cancellation, reschedule and refund rules.",
    description_bn="বাতিল, সময় পরিবর্তন ও ফেরতের নিয়ম দেখান।",
    mutating=False,
)
def get_fee_schedule(db: dict[str, Any], args: NoArgs) -> dict[str, Any]:
    return dict(db["fee_schedule"])


@tool(
    READ,
    "verify_identity",
    description="Check NID last-4 and DOB against the passenger on file.",
    description_bn="নিবন্ধিত যাত্রীর সাথে NID শেষ ৪ অঙ্ক ও জন্মতারিখ মিলান।",
    mutating=False,
)
def verify_identity(db: dict[str, Any], args: IdentityArgs) -> dict[str, Any]:
    rec = _passenger(db, args.passenger_id)
    return {
        "passenger_id": args.passenger_id,
        "verified": rec["nid_last4"] == args.nid_last4 and rec["dob"] == args.dob,
    }


@tool(
    WRITE,
    "cancel_booking",
    description="Cancel a confirmed booking before the cut-off and create a refund.",
    description_bn="নির্ধারিত সময়ের আগে নিশ্চিত বুকিং বাতিল করে ফেরত তৈরি করুন।",
    mutating=True,
)
def cancel_booking(db: dict[str, Any], args: CancelArgs) -> dict[str, Any]:
    _check_identity(db, args)
    booking = _booking(db, args.booking_id, args.passenger_id)
    if booking["status"] != "confirmed":
        raise ToolError("only a confirmed booking can be cancelled")
    journey = _journey(db, booking["journey_id"])
    departure = datetime.fromisoformat(journey["departure"])
    now = datetime.fromisoformat(db["meta"]["today"] + "T00:00:00")
    hours = (departure - now).total_seconds() / 3600
    if hours < db["fee_schedule"]["cancel_cutoff_hours"]:
        raise ToolError("past the cancellation cut-off; contact the counter")
    refund_amount = round(booking["fare"] * (1 - db["fee_schedule"]["cancel_fee_pct"] / 100))
    booking["status"] = "cancelled"
    booking["cancelled_at"] = db["meta"]["today"]
    refund = {
        "refund_id": _next_id(db, "refund", "BR-"),
        "booking_id": args.booking_id,
        "passenger_id": args.passenger_id,
        "amount": refund_amount,
        "status": "processing",
        "eta": db["fee_schedule"]["refund_days"],
    }
    db["refunds"].append(refund)
    return {"ok": True, "booking": dict(booking), "refund": refund}


@tool(
    WRITE,
    "reschedule_booking",
    description="Move a confirmed booking to another journey for a fixed fee.",
    description_bn="নির্দিষ্ট ফির বিনিময়ে নিশ্চিত বুকিং অন্য যাত্রায় সরান।",
    mutating=True,
)
def reschedule_booking(db: dict[str, Any], args: RescheduleArgs) -> dict[str, Any]:
    _check_identity(db, args)
    booking = _booking(db, args.booking_id, args.passenger_id)
    if booking["status"] != "confirmed":
        raise ToolError("only a confirmed booking can be rescheduled")
    _journey(db, args.new_journey_id)
    journey = _journey(db, booking["journey_id"])
    departure = datetime.fromisoformat(journey["departure"])
    now = datetime.fromisoformat(db["meta"]["today"] + "T00:00:00")
    if departure <= now:
        raise ToolError("this journey has already departed")
    fee = db["fee_schedule"]["reschedule_fee"]
    booking["journey_id"] = args.new_journey_id
    booking["fare"] += fee
    return {"ok": True, "booking": dict(booking), "fee": fee, "new_fare": booking["fare"]}


@tool(
    READ,
    "get_refund",
    description="Inspect the refund created for a cancelled booking.",
    description_bn="বাতিল বুকিংয়ের ফেরতের বিবরণ দেখান।",
    mutating=False,
)
def get_refund(db: dict[str, Any], args: RefundArgs) -> dict[str, Any]:
    _booking(db, args.booking_id, args.passenger_id)
    for rec in db["refunds"]:
        if rec["booking_id"] == args.booking_id:
            return dict(rec)
    raise ToolError("no refund exists for this booking")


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
        "ticket_id": _next_id(db, "ticket", "ET-"),
        "passenger_id": args.passenger_id,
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
