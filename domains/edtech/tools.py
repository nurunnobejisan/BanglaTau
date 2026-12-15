"""EdTech tools (synthetic)."""

from __future__ import annotations

from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class StudentArgs(BaseModel):
    student_id: str


class ScholarshipArgs(BaseModel):
    scholarship_id: str


class EligibilityArgs(BaseModel):
    student_id: str
    scholarship_id: str


class _Kyc(BaseModel):
    student_id: str
    nid_last4: str
    dob: str


class ScholarshipApplyArgs(_Kyc):
    scholarship_id: str


class AdmissionArgs(_Kyc):
    university: str
    program: str


def _student(db, sid):
    for s in db.get("students", []):
        if s["student_id"] == sid:
            return s
    raise ToolError(f"no student {sid}")


def _sch(db, sid):
    for s in db.get("scholarships", []):
        if s["scholarship_id"] == sid:
            return s
    raise ToolError(f"no scholarship {sid}")


def _kyc(db, args):
    s = _student(db, args.student_id)
    if s["nid_last4"] != args.nid_last4 or s["dob"] != args.dob:
        raise ToolError("KYC verification failed")
    return s


def _next(db, key, prefix):
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]}"


@tool(READ, "get_student", description="Fetch student profile (masked PII).", description_bn="শিক্ষার্থীর প্রোফাইল দেখুন (মাস্কড)।", mutating=False)
def get_student(db: dict[str, Any], args: StudentArgs) -> dict[str, Any]:
    s = _student(db, args.student_id)
    return {"student_id": s["student_id"], "name": s["name"], "gpa": s["gpa"], "district": s["district"], "status": s["status"]}


@tool(READ, "list_scholarships", description="List scholarships.", description_bn="স্কলারশিপ তালিকা দেখুন।", mutating=False)
def list_scholarships(db: dict[str, Any], args: StudentArgs) -> dict[str, Any]:
    _student(db, args.student_id)
    return {"scholarships": [dict(s) for s in db.get("scholarships", [])]}


@tool(READ, "check_scholarship_eligibility", description="Check scholarship eligibility for a student.", description_bn="স্কলারশিপ যোগ্যতা যাচাই করুন।", mutating=False)
def check_scholarship_eligibility(db: dict[str, Any], args: EligibilityArgs) -> dict[str, Any]:
    s = _student(db, args.student_id)
    sch = _sch(db, args.scholarship_id)
    eligible = s["gpa"] >= sch["min_gpa"] and s["family_income_bdt"] <= sch["max_income_bdt"] and sch["status"] == "open"
    reason = "eligible"
    if s["gpa"] < sch["min_gpa"]:
        reason = "gpa below minimum"
    elif s["family_income_bdt"] > sch["max_income_bdt"]:
        reason = "family income above limit"
    elif sch["status"] != "open":
        reason = "scholarship closed"
    return {"student_id": s["student_id"], "scholarship_id": sch["scholarship_id"], "eligible": eligible, "reason": reason}


@tool(WRITE, "submit_scholarship_application", description="Submit scholarship application after KYC if eligible.", description_bn="কেওয়াইসির পর যোগ্য হলে স্কলারশিপ আবেদন করুন।", mutating=True)
def submit_scholarship_application(db: dict[str, Any], args: ScholarshipApplyArgs) -> dict[str, Any]:
    s = _kyc(db, args)
    sch = _sch(db, args.scholarship_id)
    elig = check_scholarship_eligibility(db, EligibilityArgs(student_id=s["student_id"], scholarship_id=sch["scholarship_id"]))
    if not elig["eligible"]:
        raise ToolError(f"not eligible: {elig['reason']}")
    for a in db.get("applications", []):
        if a["student_id"] == s["student_id"] and a["scholarship_id"] == sch["scholarship_id"]:
            raise ToolError("application already exists")
    aid = _next(db, "app", "SAPP-")
    rec = {"app_id": aid, "student_id": s["student_id"], "scholarship_id": sch["scholarship_id"], "status": "submitted"}
    db.setdefault("applications", []).append(rec)
    return {"ok": True, **rec}


@tool(WRITE, "submit_university_admission", description="Submit university admission application after KYC.", description_bn="কেওয়াইসির পর বিশ্ববিদ্যালয় ভর্তি আবেদন করুন।", mutating=True)
def submit_university_admission(db: dict[str, Any], args: AdmissionArgs) -> dict[str, Any]:
    s = _kyc(db, args)
    if not args.university.strip() or not args.program.strip():
        raise ToolError("university and program required")
    for a in db.get("admissions", []):
        if a["student_id"] == s["student_id"] and a["university"] == args.university and a["program"] == args.program:
            raise ToolError("admission application already exists")
    aid = _next(db, "adm", "ADM-")
    rec = {"admission_id": aid, "student_id": s["student_id"], "university": args.university, "program": args.program, "status": "submitted"}
    db.setdefault("admissions", []).append(rec)
    return {"ok": True, **rec}


TOOLS.update(READ)
TOOLS.update(WRITE)
__all__ = ["READ", "TOOLS", "WRITE"]
