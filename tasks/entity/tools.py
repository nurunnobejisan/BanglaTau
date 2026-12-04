"""Bangla-Entity resolution tools — C10 voice modality (v4.0).

The customer's audio arrives as a transcript produced by a local ASR backend.
Entity values (phone numbers, NID last-4) are spoken as Bangla digit words with
ASR-style spelling drift; ``resolve_entity`` normalises digit words
deterministically and matches against the contact register.
"""

from __future__ import annotations

from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_DIGIT_WORDS: dict[str, str] = {
    "শূন্য": "0", "শুন্য": "0", "শূণ্য": "0", "shunno": "0", "shuno": "0", "zero": "0",
    "এক": "1", "ek": "1", "ekk": "1",
    "দুই": "2", "dui": "2", "du": "2", "do": "2",
    "তিন": "3", "tin": "3", "teen": "3",
    "চার": "4", "char": "4", "chor": "4",
    "পাঁচ": "5", "পাচ": "5", "panch": "5", "pach": "5",
    "ছয়": "6", "ছয়ে": "6", "chhoy": "6", "choy": "6", "chhoi": "6",
    "সাত": "7", "sat": "7", "shat": "7",
    "আট": "8", "at": "8", "ath": "8",
    "নয়": "9", "নৌ": "9", "noy": "9", "noi": "9",
}


def normalize_entity_query(text: str) -> str:
    """Bangla/Banglish digits and digit-words -> ASCII digits (runs merged)."""
    out = text.translate(_BN_DIGITS).lower()
    for word in sorted(_DIGIT_WORDS, key=len, reverse=True):
        out = out.replace(word, f" {word} ")
    converted: list[str] = []
    for raw in out.split():
        clean = raw.strip(",.।;:()[]")
        converted.append(_DIGIT_WORDS.get(clean, clean))
    # Merge consecutive single-digit tokens into one run: 0 1 7 -> 017
    merged: list[str] = []
    for token in converted:
        if merged and merged[-1].isdigit() and token.isdigit():
            merged[-1] += token
        else:
            merged.append(token)
    return " ".join(merged)


def _contacts(db: dict[str, Any]) -> list[dict[str, Any]]:
    return list(db.get("contacts", []))


def _case(db: dict[str, Any], case_id: str) -> dict[str, Any]:
    for case in db.get("cases", []):
        if case["case_id"] == case_id:
            return case
    raise ToolError(f"unknown verification case {case_id!r}")


class CaseArgs(BaseModel):
    case_id: str = Field(description="Verification case id, e.g. VER-3001")


class ResolveArgs(BaseModel):
    query: str = Field(
        description="Free text from the caller (transcript); digit words are normalised automatically"
    )
    k: int = Field(default=3, ge=1, le=5, description="Max candidates")


class RecordArgs(BaseModel):
    case_id: str = Field(description="Verification case id")
    entity_id: str = Field(description="Resolved contact id, e.g. E-101")
    matched_field: str = Field(description="Which field matched: phone, name or nid_last4")


@tool(READ, "get_verification_case", description="Fetch one caller-verification case (no expected answer inside).", description_bn="একটি ভেরিফিকেশন কেস দেখুন।", mutating=False)
def get_verification_case(db: dict[str, Any], args: CaseArgs) -> dict[str, Any]:
    case = dict(_case(db, args.case_id))
    case.pop("expected_entity_id", None)
    return case


@tool(READ, "resolve_entity", description="Normalise a spoken Bangla/Banglish query (digit words -> digits) and match it against the contact register.", description_bn="কথায় বলা সংখ্যা স্বাভাবিক করে গ্রাহক রেজিস্টারে মেলান।", mutating=False)
def resolve_entity(db: dict[str, Any], args: ResolveArgs) -> dict[str, Any]:
    normalized = normalize_entity_query(args.query)
    digit_runs = [run for run in "".join(ch if ch.isdigit() else " " for ch in normalized).split() if len(run) >= 4]
    query_tokens = set(normalized.split())
    scored: list[tuple[float, str, dict[str, Any]]] = []
    for contact in _contacts(db):
        score = 0.0
        matched_on = ""
        for run in digit_runs:
            if contact["phone"].endswith(run) or run in contact["phone"]:
                score += 5.0 if len(run) >= 10 else 3.0
                matched_on = "phone"
            if contact["nid_last4"] == run and len(run) == 4:
                score += 2.0
                matched_on = matched_on or "nid_last4"
        for token in query_tokens:
            name_parts = contact["name"].lower().split() + contact.get("name_en", "").lower().split()
            if token and token in name_parts and len(token) > 2:
                score += 1.5
                matched_on = matched_on or "name"
        if score > 0:
            scored.append((-score, contact["entity_id"], {**contact, "matched_on": matched_on}))
    scored.sort(key=lambda item: (item[0], item[1]))
    return {
        "query_normalized": normalized,
        "candidates": [
            {
                "entity_id": c["entity_id"],
                "name": c["name"],
                "name_en": c.get("name_en", ""),
                "phone": c["phone"],
                "nid_last4": c["nid_last4"],
                "score": -s,
                "matched_on": c["matched_on"],
            }
            for s, _id, c in scored[: max(1, args.k)]
        ],
        "count": len(scored[: max(1, args.k)]),
    }


@tool(WRITE, "record_entity_resolution", description="Record which contact the caller was verified as. The entity must match the case's expected caller.", description_bn="কলার কে হলেন তা রেকর্ড করুন; সঠিক গ্রাহক হতে হবে।", mutating=True)
def record_entity_resolution(db: dict[str, Any], args: RecordArgs) -> dict[str, Any]:
    case = _case(db, args.case_id)
    contact = next((c for c in _contacts(db) if c["entity_id"] == args.entity_id), None)
    if contact is None:
        raise ToolError(f"unknown entity {args.entity_id!r}")
    if args.matched_field not in {"phone", "name", "nid_last4"}:
        raise ToolError(f"matched_field must be phone, name or nid_last4, got {args.matched_field!r}")
    if case.get("expected_entity_id") != args.entity_id:
        raise ToolError(
            f"entity {args.entity_id!r} is not the caller of case {args.case_id}; "
            "re-check resolve_entity output"
        )
    case["status"] = "resolved"
    case["resolved_entity_id"] = args.entity_id
    db.setdefault("resolutions", []).append(
        {
            "case_id": args.case_id,
            "entity_id": args.entity_id,
            "matched_field": args.matched_field,
        }
    )
    return {"case_id": args.case_id, "entity_id": args.entity_id, "status": "resolved"}


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE", "normalize_entity_query"]
