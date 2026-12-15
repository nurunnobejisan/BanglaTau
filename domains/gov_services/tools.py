"""Gov services tools (synthetic)."""

from __future__ import annotations

from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class CitizenArgs(BaseModel):
    citizen_id: str


class AppArgs(BaseModel):
    app_id: str


class _Kyc(BaseModel):
    citizen_id: str
    nid_last4: str
    dob: str


class ScheduleArgs(_Kyc):
    slot: str
    center: str = Field(default="Dhaka")


def _citizen(db, cid):
    for c in db.get("citizens", []):
        if c["citizen_id"] == cid:
            return c
    raise ToolError(f"no citizen {cid}")


def _kyc(db, args):
    c = _citizen(db, args.citizen_id)
    if c["nid_last4"] != args.nid_last4 or c["dob"] != args.dob:
        raise ToolError("KYC verification failed")
    return c


def _next(db, key, prefix):
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]}"


@tool(READ, "get_citizen", description="Fetch citizen profile (masked PII).", description_bn="নাগরিক প্রোফাইল দেখুন (মাস্কড)।", mutating=False)
def get_citizen(db: dict[str, Any], args: CitizenArgs) -> dict[str, Any]:
    c = _citizen(db, args.citizen_id)
    return {"citizen_id": c["citizen_id"], "name": c["name"], "district": c["district"], "status": c["status"]}


@tool(READ, "list_appointments", description="List appointments for a citizen.", description_bn="নাগরিকের অ্যাপয়েন্টমেন্ট তালিকা দেখুন।", mutating=False)
def list_appointments(db: dict[str, Any], args: CitizenArgs) -> dict[str, Any]:
    _citizen(db, args.citizen_id)
    rows = [dict(a) for a in db.get("appointments", []) if a["citizen_id"] == args.citizen_id]
    return {"citizen_id": args.citizen_id, "appointments": rows, "count": len(rows)}


@tool(READ, "check_application_status", description="Check gov service application status.", description_bn="আবেদনের স্ট্যাটাস দেখুন।", mutating=False)
def check_application_status(db: dict[str, Any], args: AppArgs) -> dict[str, Any]:
    for a in db.get("applications", []):
        if a["app_id"] == args.app_id:
            return dict(a)
    raise ToolError(f"no application {args.app_id}")


@tool(READ, "list_available_slots", description="List available slots for nid or passport.", description_bn="NID/পাসপোর্টের খালি স্লট দেখুন।", mutating=False)
def list_available_slots(db: dict[str, Any], args: CitizenArgs) -> dict[str, Any]:
    # citizen_id unused; returns both pools
    _citizen(db, args.citizen_id)
    return dict(db.get("available_slots", {}))


def _schedule(db, args, service):
    c = _kyc(db, args)
    slots = db.setdefault("available_slots", {}).setdefault(service, [])
    if args.slot not in slots:
        raise ToolError("slot not available")
    slots.remove(args.slot)
    aid = _next(db, "appt", "GA-")
    rec = {"appt_id": aid, "citizen_id": c["citizen_id"], "service": service, "slot": args.slot, "status": "scheduled", "center": args.center}
    db.setdefault("appointments", []).append(rec)
    return {"ok": True, **rec}


@tool(WRITE, "schedule_nid_appointment", description="Schedule NID appointment after KYC.", description_bn="কেওয়াইসির পর NID অ্যাপয়েন্টমেন্ট বুক করুন।", mutating=True)
def schedule_nid_appointment(db: dict[str, Any], args: ScheduleArgs) -> dict[str, Any]:
    return _schedule(db, args, "nid")


@tool(WRITE, "schedule_passport_appointment", description="Schedule passport appointment after KYC.", description_bn="কেওয়াইসির পর পাসপোর্ট অ্যাপয়েন্টমেন্ট বুক করুন।", mutating=True)
def schedule_passport_appointment(db: dict[str, Any], args: ScheduleArgs) -> dict[str, Any]:
    return _schedule(db, args, "passport")


TOOLS.update(READ)
TOOLS.update(WRITE)
__all__ = ["READ", "TOOLS", "WRITE"]
