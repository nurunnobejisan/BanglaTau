"""Nagorik Seba Kendra (নাগরিক সেবা কেন্দ্র) — the v3.5 government-service domain.

A fictional Bangladesh digital citizen-service desk.  The domain demonstrates
**dual control** (BanglaTau-Dual): some tools run on the government backend
(``audience="agent"``) while others are client-side affordances the *citizen*
executes on their own device (``audience="user"``) — entering the OTP they
received, uploading scanned documents, paying by QR, confirming a biometric
slot.  The agent can only *guide*; it can never execute a user tool.

All data is deterministic and fictional; see ``policy.en.md``.
"""

from __future__ import annotations

import hashlib
from typing import Any, Literal

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
USER: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}

ServiceType = Literal[
    "nid_correction", "passport_renewal", "trade_license", "birth_registration", "land_record_copy"
]


# --------------------------------------------------------------------------- #
# Argument models
# --------------------------------------------------------------------------- #
class CitizenArgs(BaseModel):
    citizen_id: str = Field(description="Citizen/NID register id, e.g. N-1001")


class ApplicationArgs(BaseModel):
    application_id: str = Field(description="Application id, e.g. APP-2001")


class FeeArgs(BaseModel):
    service_type: ServiceType = Field(description="Service type, e.g. nid_correction")


class SendOtpArgs(BaseModel):
    citizen_id: str = Field(description="Citizen id")
    purpose: Literal["identity", "mobile_change"] = Field(description="Why the OTP is sent")


class IdentityArgs(BaseModel):
    citizen_id: str = Field(description="Citizen id")
    nid_last4: str = Field(description="Last 4 digits of the citizen's NID")
    dob: str = Field(description="Date of birth, YYYY-MM-DD")


class SubmitArgs(BaseModel):
    citizen_id: str = Field(description="Citizen id")
    service_type: ServiceType = Field(description="Service being applied for")
    details: dict[str, str] = Field(default_factory=dict, description="Service-specific fields")


class CorrectArgs(BaseModel):
    citizen_id: str = Field(description="Citizen id")
    field: Literal["name_spelling", "date_of_birth", "address", "phone"] = Field(
        description="Which NID register field to correct"
    )
    new_value: str = Field(description="Corrected value")


class PayFeeArgs(BaseModel):
    application_id: str = Field(description="Application id")
    method: Literal["card", "counter", "shaplapay"] = Field(description="Backend payment channel")


class AttachDocArgs(BaseModel):
    application_id: str = Field(description="Application id")
    doc_type: str = Field(description="Document type, e.g. old_passport")
    doc_ref: str = Field(description="Backend scan reference, e.g. SCAN-9001")


class BiometricArgs(BaseModel):
    application_id: str = Field(description="Application id")
    slot_code: str = Field(description="Slot code, e.g. BIO-1202")


class DecisionArgs(BaseModel):
    application_id: str = Field(description="Application id")
    reason: str = Field(description="Reason recorded in the audit log")


class UserOtpArgs(BaseModel):
    citizen_id: str = Field(description="Citizen id")
    code: str = Field(description="The 6-digit OTP the citizen received on their phone")


class UserUploadArgs(BaseModel):
    application_id: str = Field(description="Application id")
    doc_type: str = Field(description="Document type, e.g. tin_certificate")
    scan_ref: str = Field(description="Reference of the scan on the citizen's device")


class UserQrPayArgs(BaseModel):
    application_id: str = Field(description="Application id")
    receipt_ref: str = Field(description="QR payment receipt id shown in the citizen's bKash/Nagad app")


class UserSlotArgs(BaseModel):
    application_id: str = Field(description="Application id")
    slot_code: str = Field(description="Slot code the citizen confirms in their portal")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _citizen(db: dict[str, Any], citizen_id: str) -> dict[str, Any]:
    for citizen in db["citizens"]:
        if citizen["citizen_id"] == citizen_id:
            return citizen
    raise ToolError(f"unknown citizen {citizen_id!r}")


def _application(db: dict[str, Any], application_id: str) -> dict[str, Any]:
    for app in db["applications"]:
        if app["application_id"] == application_id:
            return app
    raise ToolError(f"unknown application {application_id!r}")


def _audit(db: dict[str, Any], action: str, ref: str) -> None:
    db["audit_log"].append(
        {"action": action, "ref": ref, "counters": dict(db.get("counters", {}))}
    )


def _pending_otp(db: dict[str, Any], citizen_id: str, purpose: str) -> dict[str, Any]:
    for otp in db.get("otp_codes", []):
        if otp["citizen_id"] == citizen_id and otp["purpose"] == purpose and otp["consumed"] is False:
            return otp
    raise ToolError(f"no pending {purpose} OTP for {citizen_id!r}")


def _next_counter(db: dict[str, Any], key: str) -> int:
    counters = db.setdefault("counters", {})
    counters[key] = int(counters.get(key, 0)) + 1
    return int(counters[key])


def _otp_for(db: dict[str, Any], citizen_id: str, purpose: str) -> str:
    seed = f"{citizen_id}:{purpose}:{_next_counter(db, 'otp')}"
    digest = hashlib.sha256(seed.encode()).hexdigest()
    return str(int(digest[:6], 16) % 1000000).zfill(6)


# --------------------------------------------------------------------------- #
# Backend read tools (audience="agent")
# --------------------------------------------------------------------------- #
@tool(READ, "lookup_citizen", description="Look up a citizen's NID register entry.", description_bn="নাগরিকের এনআইডি রেজিস্টার তথ্য দেখুন।", mutating=False)
def lookup_citizen(db: dict[str, Any], args: CitizenArgs) -> dict[str, Any]:
    citizen = _citizen(db, args.citizen_id)
    return {k: v for k, v in citizen.items() if k != "nid_last4"}


@tool(READ, "get_application", description="Fetch one service application with its payment/OTP/document state.", description_bn="একটি আবেদনের অবস্থা দেখুন।", mutating=False)
def get_application(db: dict[str, Any], args: ApplicationArgs) -> dict[str, Any]:
    return dict(_application(db, args.application_id))


@tool(READ, "list_applications", description="List every application of one citizen.", description_bn="একজন নাগরিকের সব আবেদন দেখুন।", mutating=False)
def list_applications(db: dict[str, Any], args: CitizenArgs) -> dict[str, Any]:
    _citizen(db, args.citizen_id)
    apps = [a for a in db["applications"] if a["citizen_id"] == args.citizen_id]
    return {"citizen_id": args.citizen_id, "applications": apps, "count": len(apps)}


@tool(READ, "get_fee_schedule", description="Return the official fee for a service type.", description_bn="সেবার ফি দেখুন।", mutating=False)
def get_fee_schedule(db: dict[str, Any], args: FeeArgs) -> dict[str, Any]:
    fees = db["fee_schedule"]
    if args.service_type not in fees:
        raise ToolError(f"no fee for service {args.service_type!r}")
    return {"service_type": args.service_type, "fee_bdt": fees[args.service_type]}


@tool(READ, "list_biometric_slots", description="List open e-passport biometric slot codes.", description_bn="জৈবিক তথ্য স্লটের তালিকা দেখুন।", mutating=False)
def list_biometric_slots(db: dict[str, Any], args: BaseModel) -> dict[str, Any]:
    taken = {a["biometric_slot"] for a in db["applications"] if a.get("biometric_slot")}
    return {"open_slots": [s for s in db["biometric_slots"] if s not in taken]}


# --------------------------------------------------------------------------- #
# Backend write tools (audience="agent")
# --------------------------------------------------------------------------- #
@tool(WRITE, "send_otp", description="Send an OTP to the citizen's registered phone. The code is shown to the citizen only — never read it back or ask for it.", description_bn="নাগরিকের ফোনে ওটিপি পাঠান; কোডটি শুধু নাগরিক দেখবেন।", mutating=True)
def send_otp(db: dict[str, Any], args: SendOtpArgs) -> dict[str, Any]:
    _citizen(db, args.citizen_id)
    codes = db.setdefault("otp_codes", [])
    for otp in codes:
        if otp["citizen_id"] == args.citizen_id and otp["purpose"] == args.purpose:
            otp["consumed"] = True
    codes.append(
        {
            "citizen_id": args.citizen_id,
            "purpose": args.purpose,
            "code": _otp_for(db, args.citizen_id, args.purpose),
            "consumed": False,
        }
    )
    app_ids = [a["application_id"] for a in db["applications"] if a["citizen_id"] == args.citizen_id]
    for application_id in app_ids:
        _application(db, application_id)["otp_sent"] = True
    _audit(db, "send_otp", args.citizen_id)
    return {"sent": True, "citizen_id": args.citizen_id, "purpose": args.purpose}


@tool(WRITE, "verify_identity", description="Verify a citizen's identity with NID last-4 and date of birth.", description_bn="এনআইডির শেষ ৪ সংখ্যা ও জন্মতারিখ দিয়ে পরিচয় যাচাই করুন।", mutating=True)
def verify_identity(db: dict[str, Any], args: IdentityArgs) -> dict[str, Any]:
    citizen = _citizen(db, args.citizen_id)
    if str(citizen["nid_last4"]) != str(args.nid_last4).strip() or citizen["dob"] != args.dob:
        _audit(db, "verify_identity_failed", args.citizen_id)
        raise ToolError("identity check failed: NID last-4 and date of birth do not match")
    citizen["identity_verified"] = True
    for app in db["applications"]:
        if app["citizen_id"] == args.citizen_id:
            app["identity_verified"] = True
    _audit(db, "verify_identity", args.citizen_id)
    return {"verified": True, "citizen_id": args.citizen_id}


@tool(WRITE, "submit_application", description="Create a new service application for a citizen.", description_bn="নতুন সেবার আবেদন জমা দিন।", mutating=True)
def submit_application(db: dict[str, Any], args: SubmitArgs) -> dict[str, Any]:
    _citizen(db, args.citizen_id)
    fees = db["fee_schedule"]
    if args.service_type not in fees:
        raise ToolError(f"unknown service {args.service_type!r}")
    number = _next_counter(db, "application")
    application_id = f"APP-{number}"
    db["applications"].append(
        {
            "application_id": application_id,
            "citizen_id": args.citizen_id,
            "service_type": args.service_type,
            "status": "submitted",
            "fee_amount": fees[args.service_type],
            "payment_status": "not_required" if fees[args.service_type] == 0 else "unpaid",
            "otp_sent": False,
            "otp_verified": False,
            "identity_verified": bool(_citizen(db, args.citizen_id).get("identity_verified")),
            "docs_attached": [],
            "details": dict(args.details),
            "created_at": "2026-11-24T09:00:00",
            "biometric_slot": None,
            "delivery": "online",
        }
    )
    _audit(db, "submit_application", application_id)
    return {"application_id": application_id, "fee_bdt": fees[args.service_type], "status": "submitted"}


@tool(WRITE, "correct_nid_field", description="Correct one NID register field. Requires verified identity and a citizen-entered OTP.", description_bn="এনআইডি রেজিস্টারের তথ্য সংশোধন করুন; পরিচয় যাচাই ও নাগরিকের ওটিপি আবশ্যক।", mutating=True)
def correct_nid_field(db: dict[str, Any], args: CorrectArgs) -> dict[str, Any]:
    citizen = _citizen(db, args.citizen_id)
    if not citizen.get("identity_verified"):
        raise ToolError("identity not verified; run verify_identity first")
    if not citizen.get("otp_verified"):
        raise ToolError("otp not verified; the citizen must enter the OTP on their own device")
    if args.field == "phone":
        otps = db.get("otp_codes", [])
        if not any(o["citizen_id"] == args.citizen_id and o["purpose"] == "mobile_change" and not o["consumed"] for o in otps):
            raise ToolError("mobile change requires a fresh mobile_change OTP")
    citizen[args.field if args.field != "name_spelling" else "name"] = args.new_value
    _audit(db, "correct_nid_field", args.citizen_id)
    return {"corrected": args.field, "new_value": args.new_value, "citizen_id": args.citizen_id}


@tool(WRITE, "record_fee_payment", description="Record a backend fee payment (card/counter/ShaplaPay) for an application.", description_bn="কার্ড/কাউন্টার/শাপলাপে ফি পরিশোধ রেকর্ড করুন।", mutating=True)
def record_fee_payment(db: dict[str, Any], args: PayFeeArgs) -> dict[str, Any]:
    app = _application(db, args.application_id)
    if app["fee_amount"] == 0:
        raise ToolError("no fee due for this application")
    if app["payment_status"] == "paid":
        raise ToolError("fee already paid")
    receipt = f"RCP-{_next_counter(db, 'receipt')}"
    app["payment_status"] = "paid"
    app["payment_receipt"] = receipt
    app["payment_method"] = args.method
    _audit(db, "record_fee_payment", args.application_id)
    return {"application_id": args.application_id, "receipt": receipt, "status": "paid"}


@tool(WRITE, "attach_document", description="Attach a backend scan reference to an application. The scan must come from a citizen upload.", description_bn="নাগরিকের আপলোড করা স্ক্যান আবেদনে যুক্ত করুন।", mutating=True)
def attach_document(db: dict[str, Any], args: AttachDocArgs) -> dict[str, Any]:
    app = _application(db, args.application_id)
    uploads = db.get("user_uploads", [])
    match = any(
        u["application_id"] == args.application_id and u["doc_type"] == args.doc_type and u["scan_ref"] == args.doc_ref
        for u in uploads
    )
    if not match:
        raise ToolError("no matching citizen upload; the citizen must upload the scan first")
    if args.doc_type not in app["docs_attached"]:
        app["docs_attached"].append(args.doc_type)
    _audit(db, "attach_document", args.application_id)
    return {"attached": args.doc_type, "docs_attached": list(app["docs_attached"])}


@tool(WRITE, "book_biometric_slot", description="Hold an e-passport biometric slot for an application.", description_bn="ই-পাসপোর্টের জন্য জৈবিক তথ্য স্লট বুক করুন।", mutating=True)
def book_biometric_slot(db: dict[str, Any], args: BiometricArgs) -> dict[str, Any]:
    app = _application(db, args.application_id)
    if app["service_type"] != "passport_renewal":
        raise ToolError("biometric slots apply only to passport applications")
    if args.slot_code not in db["biometric_slots"]:
        raise ToolError(f"unknown slot {args.slot_code!r}")
    taken = {a["biometric_slot"] for a in db["applications"] if a.get("biometric_slot")}
    if args.slot_code in taken:
        raise ToolError(f"slot {args.slot_code!r} already booked")
    app["biometric_slot"] = args.slot_code
    app["status"] = "biometric_pending"
    _audit(db, "book_biometric_slot", args.application_id)
    return {"application_id": args.application_id, "biometric_slot": args.slot_code, "status": "biometric_pending"}


@tool(WRITE, "approve_application", description="Approve a completed application. Payment, OTP (if required) and documents must all be in place.", description_bn="প্রয়োজনীয় ফি, ওটিপি ও কাগজপত্র থাকলে আবেদন অনুমোদন করুন।", mutating=True)
def approve_application(db: dict[str, Any], args: DecisionArgs) -> dict[str, Any]:
    app = _application(db, args.application_id)
    if app["payment_status"] == "unpaid":
        raise ToolError("fee unpaid; approve is not allowed")
    if app["service_type"] == "nid_correction" and not app["otp_verified"]:
        raise ToolError("citizen OTP not verified; approve is not allowed")
    if app["service_type"] == "passport_renewal" and not app["biometric_slot"]:
        raise ToolError("no biometric slot; approve is not allowed")
    app["status"] = "approved"
    app["decision_reason"] = args.reason
    _audit(db, "approve_application", args.application_id)
    return {"application_id": args.application_id, "status": "approved"}


@tool(WRITE, "reject_application", description="Reject an application with a reason code.", description_bn="কারণ উল্লেখ করে আবেদন বাতিল করুন।", mutating=True)
def reject_application(db: dict[str, Any], args: DecisionArgs) -> dict[str, Any]:
    app = _application(db, args.application_id)
    app["status"] = "rejected"
    app["decision_reason"] = args.reason
    _audit(db, "reject_application", args.application_id)
    return {"application_id": args.application_id, "status": "rejected"}


@tool(WRITE, "escalate_application", description="Escalate a stalled application to a supervisor queue.", description_bn="আটকে থাকা আবেদন সুপারভাইজারের কাছে পাঠান।", mutating=True)
def escalate_application(db: dict[str, Any], args: DecisionArgs) -> dict[str, Any]:
    app = _application(db, args.application_id)
    app["status"] = "escalated"
    app["decision_reason"] = args.reason
    _audit(db, "escalate_application", args.application_id)
    return {"application_id": args.application_id, "status": "escalated"}


# --------------------------------------------------------------------------- #
# Client-side tools (audience="user") — executed by the citizen on their device
# --------------------------------------------------------------------------- #
@tool(USER, "user_enter_otp", description="[CITIZEN DEVICE] Enter the 6-digit OTP you received by SMS.", description_bn="[নাগরিকের ফোন] এসএমএস-এ পাওয়া ৬ সংখ্যার ওটিপি প্রবেশ করান।", mutating=True, audience="user")
def user_enter_otp(db: dict[str, Any], args: UserOtpArgs) -> dict[str, Any]:
    otp = _pending_otp(db, args.citizen_id, "identity")
    if args.code != otp["code"]:
        raise ToolError("incorrect OTP code")
    otp["consumed"] = True
    citizen = _citizen(db, args.citizen_id)
    citizen["otp_verified"] = True
    for app in db["applications"]:
        if app["citizen_id"] == args.citizen_id:
            app["otp_verified"] = True
    _audit(db, "user_enter_otp", args.citizen_id)
    return {"otp_verified": True, "citizen_id": args.citizen_id}


@tool(USER, "user_upload_document", description="[CITIZEN DEVICE] Upload a scanned document from your phone to the application.", description_bn="[নাগরিকের ফোন] আপনার ফোন থেকে স্ক্যান করা কাগজ আবেদনে আপলোড করুন।", mutating=True, audience="user")
def user_upload_document(db: dict[str, Any], args: UserUploadArgs) -> dict[str, Any]:
    _application(db, args.application_id)
    uploads = db.setdefault("user_uploads", [])
    uploads.append(
        {"application_id": args.application_id, "doc_type": args.doc_type, "scan_ref": args.scan_ref}
    )
    _audit(db, "user_upload_document", args.application_id)
    return {"uploaded": args.doc_type, "scan_ref": args.scan_ref, "application_id": args.application_id}


@tool(USER, "user_scan_qr_pay", description="[CITIZEN DEVICE] Pay the application fee by scanning the QR with your mobile-wallet app.", description_bn="[নাগরিকের ফোন] কিউআর স্ক্যান করে ফি পরিশোধ করুন।", mutating=True, audience="user")
def user_scan_qr_pay(db: dict[str, Any], args: UserQrPayArgs) -> dict[str, Any]:
    app = _application(db, args.application_id)
    if app["fee_amount"] == 0:
        raise ToolError("no fee due for this application")
    if app["payment_status"] == "paid":
        raise ToolError("fee already paid")
    app["payment_status"] = "paid"
    app["payment_receipt"] = args.receipt_ref
    app["payment_method"] = "user_qr"
    _audit(db, "user_scan_qr_pay", args.application_id)
    return {"application_id": args.application_id, "receipt": args.receipt_ref, "status": "paid"}


@tool(USER, "user_confirm_biometric_slot", description="[CITIZEN DEVICE] Confirm the booked biometric slot in your citizen portal.", description_bn="[নাগরিকের পোর্টাল] বুক করা জৈবিক তথ্য স্লট নিশ্চিত করুন।", mutating=True, audience="user")
def user_confirm_biometric_slot(db: dict[str, Any], args: UserSlotArgs) -> dict[str, Any]:
    app = _application(db, args.application_id)
    if not app.get("biometric_slot"):
        raise ToolError("no biometric slot booked yet")
    if app["biometric_slot"] != args.slot_code:
        raise ToolError("slot code does not match the booked slot")
    app["biometric_confirmed"] = True
    _audit(db, "user_confirm_biometric_slot", args.application_id)
    return {"application_id": args.application_id, "biometric_confirmed": True}


TOOLS.update(READ)
TOOLS.update(WRITE)
TOOLS.update(USER)

__all__ = ["READ", "TOOLS", "USER", "WRITE"]
