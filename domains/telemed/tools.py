"""Telemed tools (synthetic) — appointments, refills, triage, PII guardrails."""

from __future__ import annotations

from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class PatientArgs(BaseModel):
    patient_id: str = Field(description="Patient id, e.g. PT-9001")


class DoctorArgs(BaseModel):
    doctor_id: str = Field(description="Doctor id, e.g. DR-1001")


class _KycPatientArgs(BaseModel):
    patient_id: str = Field(description="Patient id")
    nid_last4: str = Field(description="Patient NID last-4")
    dob: str = Field(description="Patient DOB YYYY-MM-DD")


class ScheduleArgs(_KycPatientArgs):
    doctor_id: str = Field(description="Doctor id")
    slot: str = Field(description="Appointment slot, e.g. 2026-12-17 10:00")
    reason: str = Field(description="Visit reason")


class RefillArgs(_KycPatientArgs):
    rx_id: str = Field(description="Prescription id")


class TriageArgs(_KycPatientArgs):
    symptoms: str = Field(description="Symptoms summary")
    severity: str = Field(description="Severity: routine|urgent|emergency")


def _patient(db: dict[str, Any], patient_id: str) -> dict[str, Any]:
    for p in db.get("patients", []):
        if p["patient_id"] == patient_id:
            return p
    raise ToolError(f"no patient {patient_id}")


def _doctor(db: dict[str, Any], doctor_id: str) -> dict[str, Any]:
    for d in db.get("doctors", []):
        if d["doctor_id"] == doctor_id:
            return d
    raise ToolError(f"no doctor {doctor_id}")


def _rx(db: dict[str, Any], rx_id: str) -> dict[str, Any]:
    for r in db.get("prescriptions", []):
        if r["rx_id"] == rx_id:
            return r
    raise ToolError(f"no prescription {rx_id}")


def _check_kyc(db: dict[str, Any], args: _KycPatientArgs) -> dict[str, Any]:
    p = _patient(db, args.patient_id)
    if p["nid_last4"] != args.nid_last4 or p["dob"] != args.dob:
        raise ToolError("KYC verification failed: NID last-4 or DOB does not match patient")
    return p


def _next_id(db: dict[str, Any], key: str, prefix: str) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]}"


def _mask_phone(phone: str) -> str:
    return phone[:3] + "****" + phone[-2:]


@tool(READ, "get_patient", description="Fetch patient profile (PII-masked). No NID/DOB exposed.", description_bn="রোগীর প্রোফাইল দেখুন (PII মাস্ক করা)।", mutating=False)
def get_patient(db: dict[str, Any], args: PatientArgs) -> dict[str, Any]:
    p = _patient(db, args.patient_id)
    return {"patient_id": p["patient_id"], "name": p["name"], "phone_masked": _mask_phone(p["phone"]), "status": p["status"]}


@tool(READ, "list_doctors", description="List doctors and available slots.", description_bn="ডাক্তার ও খালি স্লটের তালিকা দেখুন।", mutating=False)
def list_doctors(db: dict[str, Any], args: PatientArgs) -> dict[str, Any]:  # args unused but keeps simple schema
    _ = args
    return {"doctors": [dict(d) for d in db.get("doctors", [])], "count": len(db.get("doctors", []))}


@tool(READ, "list_appointments", description="List appointments for a patient.", description_bn="রোগীর অ্যাপয়েন্টমেন্ট তালিকা দেখুন।", mutating=False)
def list_appointments(db: dict[str, Any], args: PatientArgs) -> dict[str, Any]:
    _patient(db, args.patient_id)
    rows = [dict(a) for a in db.get("appointments", []) if a["patient_id"] == args.patient_id]
    return {"patient_id": args.patient_id, "appointments": rows, "count": len(rows)}


@tool(READ, "list_prescriptions", description="List prescriptions for a patient (no PII).", description_bn="রোগীর প্রেসক্রিপশন তালিকা দেখুন।", mutating=False)
def list_prescriptions(db: dict[str, Any], args: PatientArgs) -> dict[str, Any]:
    _patient(db, args.patient_id)
    rows = [dict(r) for r in db.get("prescriptions", []) if r["patient_id"] == args.patient_id]
    return {"patient_id": args.patient_id, "prescriptions": rows, "count": len(rows)}


@tool(WRITE, "schedule_appointment", description="Schedule appointment after KYC. Slot must be available for the doctor.", description_bn="কেওয়াইসির পর ডাক্তারের খালি স্লটে অ্যাপয়েন্টমেন্ট বুক করুন।", mutating=True)
def schedule_appointment(db: dict[str, Any], args: ScheduleArgs) -> dict[str, Any]:
    p = _check_kyc(db, args)
    d = _doctor(db, args.doctor_id)
    if args.slot not in d.get("slots", []):
        raise ToolError("slot not available for this doctor")
    for a in db.get("appointments", []):
        if a["doctor_id"] == d["doctor_id"] and a["slot"] == args.slot and a["status"] == "scheduled":
            raise ToolError("slot already booked")
    d["slots"].remove(args.slot)
    aid = _next_id(db, "appt", "AP-")
    rec = {"appt_id": aid, "patient_id": p["patient_id"], "doctor_id": d["doctor_id"], "slot": args.slot, "status": "scheduled", "reason": args.reason}
    db.setdefault("appointments", []).append(rec)
    return {"ok": True, "appt_id": aid, "patient_id": p["patient_id"], "doctor_id": d["doctor_id"], "slot": args.slot, "status": "scheduled"}


@tool(WRITE, "request_prescription_refill", description="Request prescription refill after KYC. Allowed only when prescription is active and refills_remaining > 0.", description_bn="কেওয়াইসির পর প্রেসক্রিপশন রিফিল চান (শুধু সক্রিয় ও রিফিল বাকি থাকলে)।", mutating=True)
def request_prescription_refill(db: dict[str, Any], args: RefillArgs) -> dict[str, Any]:
    p = _check_kyc(db, args)
    r = _rx(db, args.rx_id)
    if r["patient_id"] != p["patient_id"]:
        raise ToolError("prescription does not belong to this patient")
    if r["status"] != "active":
        raise ToolError(f"prescription is {r['status']}")
    if int(r.get("refills_remaining", 0)) <= 0:
        raise ToolError("no refills remaining")
    r["refills_remaining"] = int(r["refills_remaining"]) - 1
    r["last_refill_date"] = db.get("meta", {}).get("today", "2026-12-16")
    rid = _next_id(db, "refill", "RFQ-")
    rec = {"refill_id": rid, "rx_id": r["rx_id"], "patient_id": p["patient_id"], "status": "approved", "remaining_after": r["refills_remaining"]}
    db.setdefault("refill_requests", []).append(rec)
    return {"ok": True, "refill_id": rid, "rx_id": r["rx_id"], "remaining_after": r["refills_remaining"], "status": "approved"}


@tool(WRITE, "escalate_triage", description="Escalate a triage request after KYC. Emergency severity creates emergency ticket; routine/urgent create standard ticket.", description_bn="কেওয়াইসির পর ট্রায়াজ এস্কালেট করুন। জরুরি হলে ইমার্জেন্সি টিকিট হবে।", mutating=True)
def escalate_triage(db: dict[str, Any], args: TriageArgs) -> dict[str, Any]:
    p = _check_kyc(db, args)
    sev = args.severity.lower().strip()
    if sev not in {"routine", "urgent", "emergency"}:
        raise ToolError("severity must be routine, urgent, or emergency")
    tid = _next_id(db, "triage", "TRG-")
    status = "emergency_escalated" if sev == "emergency" else "queued"
    action = "connect_er_now" if sev == "emergency" else ("prioritize_nurse_callback" if sev == "urgent" else "schedule_callback")
    rec = {"triage_id": tid, "patient_id": p["patient_id"], "symptoms": args.symptoms, "severity": sev, "status": status, "action": action}
    db.setdefault("triage_tickets", []).append(rec)
    return {"ok": True, "triage_id": tid, "severity": sev, "status": status, "action": action}


TOOLS.update(READ)
TOOLS.update(WRITE)
__all__ = ["READ", "TOOLS", "WRITE"]
