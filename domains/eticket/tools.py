"""eTicket tools (synthetic) — booking lookup, refund windows, seat changes."""

from __future__ import annotations

from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class BookingArgs(BaseModel):
    booking_id: str = Field(description="Booking id, e.g. BK-3001")


class TripArgs(BaseModel):
    trip_id: str = Field(description="Trip id, e.g. ET-2001")


class PassengerArgs(BaseModel):
    passenger_id: str = Field(description="Passenger id, e.g. PS-1001")


class _KycPassengerArgs(BaseModel):
    passenger_id: str = Field(description="Passenger id")
    nid_last4: str = Field(description="Passenger NID last-4")
    dob: str = Field(description="Passenger DOB YYYY-MM-DD")


class ChangeSeatArgs(_KycPassengerArgs):
    booking_id: str = Field(description="Booking id")
    new_seat: str = Field(description="New seat code, e.g. A3")


class RefundArgs(_KycPassengerArgs):
    booking_id: str = Field(description="Booking id")
    reason: str = Field(description="Refund reason")


def _passenger(db: dict[str, Any], passenger_id: str) -> dict[str, Any]:
    for p in db.get("passengers", []):
        if p["passenger_id"] == passenger_id:
            return p
    raise ToolError(f"no passenger {passenger_id}")


def _trip(db: dict[str, Any], trip_id: str) -> dict[str, Any]:
    for t in db.get("trips", []):
        if t["trip_id"] == trip_id:
            return t
    raise ToolError(f"no trip {trip_id}")


def _booking(db: dict[str, Any], booking_id: str) -> dict[str, Any]:
    for b in db.get("bookings", []):
        if b["booking_id"] == booking_id:
            return b
    raise ToolError(f"no booking {booking_id}")


def _check_kyc(db: dict[str, Any], args: _KycPassengerArgs) -> dict[str, Any]:
    p = _passenger(db, args.passenger_id)
    if p["nid_last4"] != args.nid_last4 or p["dob"] != args.dob:
        raise ToolError("KYC verification failed: NID last-4 or DOB does not match passenger")
    return p


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]}"


@tool(READ, "get_booking", description="Fetch booking details including seat, status, and refund window.", description_bn="বুকিংয়ের সিট, স্ট্যাটাস ও রিফান্ড উইন্ডো দেখুন।", mutating=False)
def get_booking(db: dict[str, Any], args: BookingArgs) -> dict[str, Any]:
    return dict(_booking(db, args.booking_id))


@tool(READ, "get_trip", description="Fetch trip details (mode, route, departure, fare, seats).", description_bn="ট্রিপের রুট, সময়, ভাড়া ও সিট তথ্য দেখুন।", mutating=False)
def get_trip(db: dict[str, Any], args: TripArgs) -> dict[str, Any]:
    t = _trip(db, args.trip_id)
    return {k: v for k, v in t.items() if k != "booked_seats"} | {"booked_seats": list(t.get("booked_seats", []))}


@tool(READ, "list_bookings", description="List bookings for a passenger.", description_bn="একজন যাত্রীর বুকিংগুলোর তালিকা দেখুন।", mutating=False)
def list_bookings(db: dict[str, Any], args: PassengerArgs) -> dict[str, Any]:
    _passenger(db, args.passenger_id)
    rows = [dict(b) for b in db.get("bookings", []) if b["passenger_id"] == args.passenger_id]
    return {"passenger_id": args.passenger_id, "bookings": rows, "count": len(rows)}


@tool(READ, "list_available_seats", description="List available seats for a trip.", description_bn="একটি ট্রিপের খালি সিট দেখুন।", mutating=False)
def list_available_seats(db: dict[str, Any], args: TripArgs) -> dict[str, Any]:
    t = _trip(db, args.trip_id)
    booked = set(t.get("booked_seats", []))
    available = [s for s in t["seats"] if s not in booked]
    return {"trip_id": t["trip_id"], "available_seats": available, "count": len(available)}


@tool(WRITE, "change_seat", description="Change seat for a confirmed booking after passenger KYC. New seat must be available on the same trip.", description_bn="কেওয়াইসির পর কনফার্মড বুকিংয়ের সিট বদলান (নতুন সিট খালি থাকতে হবে)।", mutating=True)
def change_seat(db: dict[str, Any], args: ChangeSeatArgs) -> dict[str, Any]:
    p = _check_kyc(db, args)
    b = _booking(db, args.booking_id)
    if b["passenger_id"] != p["passenger_id"]:
        raise ToolError("booking does not belong to this passenger")
    if b["status"] != "confirmed":
        raise ToolError(f"booking is {b['status']}; seat change allowed only for confirmed bookings")
    t = _trip(db, b["trip_id"])
    if args.new_seat == b["seat"]:
        raise ToolError("new seat is the same as current seat")
    if args.new_seat not in t["seats"]:
        raise ToolError(f"seat {args.new_seat} does not exist on this trip")
    if args.new_seat in t.get("booked_seats", []):
        raise ToolError(f"seat {args.new_seat} is not available")
    old = b["seat"]
    booked = t.setdefault("booked_seats", [])
    if old in booked:
        booked.remove(old)
    booked.append(args.new_seat)
    b["seat"] = args.new_seat
    cid = _next_id(db, "change", "SC-")
    rec = {"change_id": cid, "booking_id": b["booking_id"], "passenger_id": p["passenger_id"], "trip_id": t["trip_id"], "old_seat": old, "new_seat": args.new_seat}
    db.setdefault("seat_changes", []).append(rec)
    return {"ok": True, "change_id": cid, "booking_id": b["booking_id"], "old_seat": old, "new_seat": args.new_seat}


@tool(WRITE, "request_refund", description="Request refund for a confirmed booking after KYC. Allowed only within refundable window; amount uses booking refund_percent.", description_bn="কেওয়াইসির পর কনফার্মড বুকিংয়ের রিফান্ড চান (রিফান্ড উইন্ডোর মধ্যে হতে হবে)।", mutating=True)
def request_refund(db: dict[str, Any], args: RefundArgs) -> dict[str, Any]:
    p = _check_kyc(db, args)
    b = _booking(db, args.booking_id)
    if b["passenger_id"] != p["passenger_id"]:
        raise ToolError("booking does not belong to this passenger")
    if b["status"] != "confirmed":
        raise ToolError(f"booking is {b['status']}; refund allowed only for confirmed bookings")
    today = db.get("meta", {}).get("today", "2026-12-16")
    if today > b["refundable_until"][:10]:
        raise ToolError(f"refund window closed (refundable until {b['refundable_until']})")
    percent = int(b.get("refund_percent", 0))
    if percent <= 0:
        raise ToolError("booking is not refundable")
    amount = int(b["paid_bdt"]) * percent // 100
    b["status"] = "refunded"
    b["refunded_bdt"] = amount
    t = _trip(db, b["trip_id"])
    booked = t.setdefault("booked_seats", [])
    if b["seat"] in booked:
        booked.remove(b["seat"])
    rid = _next_id(db, "refund", "RF-")
    rec = {"refund_id": rid, "booking_id": b["booking_id"], "passenger_id": p["passenger_id"], "trip_id": b["trip_id"], "refund_percent": percent, "refunded_bdt": amount, "reason": args.reason, "status": "refunded"}
    db.setdefault("refunds", []).append(rec)
    return {"ok": True, "refund_id": rid, "booking_id": b["booking_id"], "refund_percent": percent, "refunded_bdt": amount, "status": "refunded"}


TOOLS.update(READ)
TOOLS.update(WRITE)
__all__ = ["READ", "TOOLS", "WRITE"]
