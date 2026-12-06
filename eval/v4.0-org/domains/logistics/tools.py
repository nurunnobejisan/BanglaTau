"""DeshCourier (logistics) tools — deterministic, pure-Python, no network."""

from __future__ import annotations

from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class ParcelArgs(BaseModel):
    parcel_id: str = Field(description="Parcel tracking ID, e.g. DC-4001")


class PhoneArgs(BaseModel):
    phone: str = Field(description="11-digit customer phone, e.g. 01000000301")


class HubArgs(BaseModel):
    hub_name: str = Field(description="Hub name, e.g. 'Mirpur Hub'")


class VerifyCustomerArgs(BaseModel):
    phone: str = Field(description="Customer phone number")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth, YYYY-MM-DD")


class _AuthParcelArgs(VerifyCustomerArgs):
    parcel_id: str = Field(description="Parcel tracking ID")


class SchedulePickupArgs(VerifyCustomerArgs):
    pickup_address: str = Field(description="Pickup street address")
    destination_hub: str = Field(description="Destination hub name")
    recipient_phone: str = Field(description="Recipient 11-digit phone number")
    weight_kg: int = Field(ge=1, le=25, description="Weight in kg (1..25)")
    cod_amount: int = Field(ge=0, le=50000, description="COD collection amount in BDT")
    express: bool = Field(default=False, description="True for same/next-day express (+40 BDT)")


class UpdateCodArgs(_AuthParcelArgs):
    new_cod_amount: int = Field(ge=0, le=50000, description="Updated COD amount in BDT")


class RerouteArgs(_AuthParcelArgs):
    new_address: str = Field(description="Updated delivery street address")
    new_hub: str = Field(description="Updated destination hub name")


class RescheduleArgs(_AuthParcelArgs):
    delivery_date: str = Field(description="New delivery date YYYY-MM-DD")


class ClaimArgs(_AuthParcelArgs):
    claim_amount: int = Field(ge=1, le=5000, description="Claimed compensation in BDT")
    reason: str = Field(description="Short damage or loss description")


class ReturnArgs(_AuthParcelArgs):
    reason: str = Field(description="Return-to-merchant reason")


def _customer(db: dict[str, Any], phone: str) -> dict[str, Any]:
    for c in db["customers"]:
        if c["phone"] == phone:
            return c
    raise ToolError(f"no customer record found for {phone}")


def _check_identity(db: dict[str, Any], args: VerifyCustomerArgs) -> dict[str, Any]:
    c = _customer(db, args.phone)
    if c["nid_last4"] != args.nid_last4 or c["dob"] != args.dob:
        raise ToolError("identity verification failed: NID last4 or DOB mismatch")
    return c


def _parcel(db: dict[str, Any], parcel_id: str) -> dict[str, Any]:
    for p in db["parcels"]:
        if p["parcel_id"] == parcel_id:
            return p
    raise ToolError(f"no parcel found with id {parcel_id}")


def _hub(db: dict[str, Any], hub_name: str) -> dict[str, Any]:
    for h in db["hubs"]:
        if h["hub_name"].lower() == hub_name.lower():
            return h
    raise ToolError(f"unknown hub {hub_name!r}")


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]}"


@tool(
    READ,
    "track_parcel",
    description="Track a DeshCourier parcel by parcel_id.",
    description_bn="parcel_id দিয়ে দেশ কুরিয়ারের পার্সেল ট্র্যাক করুন।",
    mutating=False,
)
def track_parcel(db: dict[str, Any], args: ParcelArgs) -> dict[str, Any]:
    return dict(_parcel(db, args.parcel_id))


@tool(
    READ,
    "list_customer_parcels",
    description="List all parcels sent by a customer phone number.",
    description_bn="গ্রাহকের ফোন নম্বর দিয়ে পাঠানো সব পার্সেলের তালিকা দেখুন।",
    mutating=False,
)
def list_customer_parcels(db: dict[str, Any], args: PhoneArgs) -> dict[str, Any]:
    _customer(db, args.phone)
    hits = [dict(p) for p in db["parcels"] if p["sender_phone"] == args.phone]
    return {"phone": args.phone, "parcels": hits, "count": len(hits)}


@tool(
    READ,
    "get_hub_status",
    description="Inspect a DeshCourier hub operational status and backlog hours.",
    description_bn="দেশ কুরিয়ার হাবের অবস্থা ও বিলম্বের সময় দেখুন।",
    mutating=False,
)
def get_hub_status(db: dict[str, Any], args: HubArgs) -> dict[str, Any]:
    return dict(_hub(db, args.hub_name))


@tool(
    READ,
    "verify_customer",
    description="Verify sender NID last-4 and DOB (read-only).",
    description_bn="গ্রাহকের NID শেষ ৪ অঙ্ক ও জন্মতারিখ যাচাই করুন।",
    mutating=False,
)
def verify_customer(db: dict[str, Any], args: VerifyCustomerArgs) -> dict[str, Any]:
    c = _customer(db, args.phone)
    ok = c["nid_last4"] == args.nid_last4 and c["dob"] == args.dob
    return {"phone": args.phone, "verified": ok}


@tool(
    WRITE,
    "schedule_pickup",
    description="Schedule a new parcel pickup and compute delivery fee (Dhaka 60 / outside 120, +25/kg over 1kg, +40 express).",
    description_bn="নতুন পার্সেল পিকআপ বুক করুন এবং ডেলিভারি চার্জ হিসাব করুন।",
    mutating=True,
)
def schedule_pickup(db: dict[str, Any], args: SchedulePickupArgs) -> dict[str, Any]:
    _check_identity(db, args)
    hub = _hub(db, args.destination_hub)
    sched = db["fee_schedule"]
    base = sched["dhaka_base_fee"] if hub["city"] == "Dhaka" else sched["outside_dhaka_fee"]
    extra = max(0, args.weight_kg - 1) * sched["extra_kg_fee"]
    express_fee = sched["express_surcharge"] if args.express else 0
    total_fee = base + extra + express_fee
    parcel_id = _next_id(db, "parcel", "DC-")
    pickup_id = _next_id(db, "pickup", "PU-")
    parcel = {
        "parcel_id": parcel_id,
        "sender_phone": args.phone,
        "recipient_phone": args.recipient_phone,
        "address": args.pickup_address,
        "hub": hub["hub_name"],
        "status": "booked",
        "cod_amount": args.cod_amount,
        "declared_value": max(args.cod_amount, 500),
        "weight_kg": args.weight_kg,
        "delivery_date": "2026-11-29" if args.express else "2026-11-30",
        "return_initiated": False,
    }
    pickup = {
        "pickup_id": pickup_id,
        "parcel_id": parcel_id,
        "phone": args.phone,
        "pickup_address": args.pickup_address,
        "fee": total_fee,
        "express": args.express,
        "at": db["meta"]["today"],
    }
    db["parcels"].append(parcel)
    db["pickups"].append(pickup)
    return {"ok": True, "parcel_id": parcel_id, "pickup_id": pickup_id, "fee": total_fee}


@tool(
    WRITE,
    "update_cod_amount",
    description="Update COD amount for an active parcel before out_for_delivery/delivered.",
    description_bn="ডেলিভারিতে বের হওয়ার আগে পার্সেলের COD টাকার পরিমাণ পরিবর্তন করুন।",
    mutating=True,
)
def update_cod_amount(db: dict[str, Any], args: UpdateCodArgs) -> dict[str, Any]:
    _check_identity(db, args)
    p = _parcel(db, args.parcel_id)
    if p["sender_phone"] != args.phone:
        raise ToolError("only the sender can modify COD amount")
    if p["status"] in {"out_for_delivery", "delivered", "returned"}:
        raise ToolError(f"cannot change COD once parcel is {p['status']}")
    p["cod_amount"] = args.new_cod_amount
    return {"ok": True, "parcel_id": p["parcel_id"], "cod_amount": p["cod_amount"]}


@tool(
    WRITE,
    "reroute_delivery_address",
    description="Reroute parcel address/hub (adds 40 BDT reroute fee if changing hub).",
    description_bn="পার্সেলের ডেলিভারি ঠিকানা/হাব পরিবর্তন করুন (হাব বদলালে ৪০৳ ফি)।",
    mutating=True,
)
def reroute_delivery_address(db: dict[str, Any], args: RerouteArgs) -> dict[str, Any]:
    _check_identity(db, args)
    p = _parcel(db, args.parcel_id)
    if p["sender_phone"] != args.phone:
        raise ToolError("only the sender can reroute this parcel")
    if p["status"] not in db["fee_schedule"]["reroutable_statuses"]:
        raise ToolError(f"parcel in status {p['status']} cannot be rerouted")
    hub = _hub(db, args.new_hub)
    fee = db["fee_schedule"]["reroute_fee"] if hub["hub_name"] != p["hub"] else 0
    p["address"] = args.new_address
    p["hub"] = hub["hub_name"]
    return {"ok": True, "parcel_id": p["parcel_id"], "hub": p["hub"], "reroute_fee": fee}


@tool(
    WRITE,
    "reschedule_delivery",
    description="Change the scheduled delivery date before delivered/returned.",
    description_bn="পার্সেল ডেলিভারির নতুন তারিখ নির্ধারণ করুন।",
    mutating=True,
)
def reschedule_delivery(db: dict[str, Any], args: RescheduleArgs) -> dict[str, Any]:
    _check_identity(db, args)
    p = _parcel(db, args.parcel_id)
    if p["sender_phone"] != args.phone:
        raise ToolError("only the sender can reschedule delivery")
    if p["status"] in {"delivered", "returned"}:
        raise ToolError(f"cannot reschedule parcel in status {p['status']}")
    p["delivery_date"] = args.delivery_date
    return {"ok": True, "parcel_id": p["parcel_id"], "delivery_date": p["delivery_date"]}


@tool(
    WRITE,
    "file_damage_claim",
    description="Open a compensation claim for a damaged_hold parcel (capped at declared value and 5,000 BDT).",
    description_bn="ক্ষতিগ্রস্ত পার্সেলের জন্য ক্ষতিপূরণ দাবি দায়ের করুন (ঘোষিত মূল্য ও সর্বোচ্চ ৫,০০০৳ সীমায়)।",
    mutating=True,
)
def file_damage_claim(db: dict[str, Any], args: ClaimArgs) -> dict[str, Any]:
    _check_identity(db, args)
    p = _parcel(db, args.parcel_id)
    if p["sender_phone"] != args.phone:
        raise ToolError("only the sender can file a claim")
    if p["status"] != "damaged_hold":
        raise ToolError("damage claims apply only to parcels in damaged_hold status")
    cap = min(p["declared_value"], db["fee_schedule"]["max_claim_bdt"])
    if args.claim_amount > cap:
        raise ToolError(f"claim exceeds allowed cap of {cap} BDT")
    if any(c["parcel_id"] == args.parcel_id for c in db["claims"]):
        raise ToolError("a claim already exists for this parcel")
    claim_id = _next_id(db, "claim", "CLM-")
    claim = {
        "claim_id": claim_id,
        "parcel_id": args.parcel_id,
        "phone": args.phone,
        "amount": args.claim_amount,
        "reason": args.reason,
        "status": "approved",
        "filed_at": db["meta"]["today"],
    }
    db["claims"].append(claim)
    return {"ok": True, "claim_id": claim_id, "approved_amount": args.claim_amount}


@tool(
    WRITE,
    "mark_return_to_merchant",
    description="Initiate return-to-merchant for an undelivered parcel.",
    description_bn="অবিতরিত পার্সেল মার্চেন্টের কাছে ফেরত পাঠানোর নির্দেশ দিন।",
    mutating=True,
)
def mark_return_to_merchant(db: dict[str, Any], args: ReturnArgs) -> dict[str, Any]:
    _check_identity(db, args)
    p = _parcel(db, args.parcel_id)
    if p["sender_phone"] != args.phone:
        raise ToolError("only the sender can mark return to merchant")
    if p["status"] == "delivered":
        raise ToolError("delivered parcels cannot be marked for return")
    p["return_initiated"] = True
    p["status"] = "returned"
    return {"ok": True, "parcel_id": p["parcel_id"], "status": p["status"]}


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE"]
