"""Multi-session memory, SLA clocks, and ticket persistence for BanglaTau C11.

The C11 condition (BanglaTau-Persist) evaluates what happens *between*
conversations: a customer returns after 24/48/72 hours, the agent must recall
the earlier ticket, decide whether the SLA window has expired, and apply the
late-resolution compensation rules from the knowledge store.

Everything here is deterministic.  The only clock is ``state["meta"]["now"]``
and it moves only through ``advance_clock``; no wall-clock time or randomness
is consulted.  That keeps oracle replay and database-state hashing sound.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from banglatau.domain_api import ToolError, ToolSpec, tool
from banglatau.hashing import canonical_json, db_hash

__all__ = [
    "CLOCK_FORMAT",
    "TOOLS",
    "EnvironmentController",
    "KnowledgeStore",
    "SLARule",
    "advance_clock",
    "apply_clock",
    "build_state_from_root",
    "get_sla_status",
    "open_case",
    "recall_ticket_memory",
    "refresh_state",
    "resolve_case",
]

CLOCK_FORMAT = "%Y-%m-%dT%H:%M:%S"

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}

Priority = Literal["standard", "urgent"]
AddressForm = Literal["tui", "tumi", "apni"]


# --------------------------------------------------------------------------- #
# Knowledge store
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class SLARule:
    """One domain/priority SLA rule and its late-resolution compensation."""

    standard_hours: int
    urgent_hours: int
    compensation_per_hour: int
    compensation_cap: int

    def hours_for(self, priority: str) -> int:
        return self.urgent_hours if priority == "urgent" else self.standard_hours


class KnowledgeStore:
    """SLA and compensation rules loaded from the domain's policy JSON.

    The rules are deliberately data, not code: an enterprise fork can replace
    them with its own SOP without touching the environment.
    """

    def __init__(self, rules: dict[str, dict[str, Any]]):
        self._rules = rules

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> KnowledgeStore:
        rules = state.get("sla_rules")
        if not isinstance(rules, dict):
            raise ToolError("knowledge store is missing sla_rules")
        return cls(rules)

    @classmethod
    def from_root(cls, root: Path) -> KnowledgeStore:
        path = root / "sla_rules.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = json.loads((root / "db.json").read_text(encoding="utf-8")).get("sla_rules", {})
        if not isinstance(data, dict):
            raise ToolError(f"invalid SLA rules in {path}")
        return cls(data)

    def rule_for(self, domain: str, priority: str = "standard") -> SLARule:
        raw = self._rules.get(domain)
        if not isinstance(raw, dict):
            raise ToolError(f"no SLA rule for domain {domain!r}")
        return SLARule(
            standard_hours=int(raw.get("standard", 48)),
            urgent_hours=int(raw.get("urgent", 24)),
            compensation_per_hour=int(raw.get("compensation_per_hour", 0)),
            compensation_cap=int(raw.get("compensation_cap", 0)),
        )

    def sla_hours(self, domain: str, priority: str = "standard") -> int:
        return self.rule_for(domain, priority).hours_for(priority)

    def compensation(self, domain: str, hours_late: int) -> int:
        if hours_late <= 0:
            return 0
        rule = self.rule_for(domain)
        return min(rule.compensation_cap, hours_late * rule.compensation_per_hour)


# --------------------------------------------------------------------------- #
# Clock / state helpers
# --------------------------------------------------------------------------- #
def _parse_clock(value: str) -> datetime:
    try:
        return datetime.strptime(value, CLOCK_FORMAT)
    except ValueError as exc:
        raise ToolError(f"invalid clock value {value!r}; expected {CLOCK_FORMAT}") from exc


def _format_clock(value: datetime) -> str:
    return value.strftime(CLOCK_FORMAT)


def _now(db: dict[str, Any]) -> datetime:
    meta = db.get("meta")
    if not isinstance(meta, dict) or "now" not in meta:
        raise ToolError("multi-session state is missing meta.now")
    return _parse_clock(str(meta["now"]))


def _set_now(db: dict[str, Any], value: datetime) -> None:
    db.setdefault("meta", {})["now"] = _format_clock(value)


def _session(db: dict[str, Any]) -> int:
    return int(db.get("meta", {}).get("session", 1))


def _customer(db: dict[str, Any], customer_id: str) -> dict[str, Any]:
    for customer in db.get("customers", []):
        if customer.get("customer_id") == customer_id:
            return customer
    raise ToolError(f"unknown customer {customer_id!r}")


def _case(db: dict[str, Any], case_id: str) -> dict[str, Any]:
    for case in db.get("cases", []):
        if case.get("case_id") == case_id:
            return case
    raise ToolError(f"unknown case {case_id!r}")


def _reference(db: dict[str, Any], reference_id: str) -> dict[str, Any]:
    for ref in db.get("references", []):
        if ref.get("reference_id") == reference_id:
            return ref
    raise ToolError(f"unknown reference {reference_id!r}")


def _hours_between(later: datetime, earlier: datetime) -> int:
    return int((later - earlier).total_seconds() // 3600)


def _case_payload(case: dict[str, Any]) -> dict[str, Any]:
    return dict(case)


def _next_case_id(db: dict[str, Any]) -> str:
    counters = db.setdefault("counters", {})
    number = int(counters.get("case", 0)) + 1
    counters["case"] = number
    return f"CASE-{number:04d}"


def _append_note(db: dict[str, Any], case: dict[str, Any], text: str, author: str = "agent") -> None:
    notes = case.setdefault("notes", [])
    notes.append(
        {
            "at": str(db.get("meta", {}).get("now")),
            "session": _session(db),
            "author": author,
            "text": text,
        }
    )
    case["updated_at"] = str(db.get("meta", {}).get("now"))


def _ledger_total(db: dict[str, Any], customer_id: str) -> int:
    return sum(
        int(entry.get("amount", 0))
        for entry in db.get("ledger", [])
        if entry.get("customer_id") == customer_id
    )


def refresh_state(db: dict[str, Any], *, auto_escalate: bool = True) -> dict[str, Any]:
    """Recompute SLA states, mature pending references, and auto-escalate.

    Called by ``advance_clock`` and by every read tool that exposes SLA status,
    so the state is always internally consistent even after a direct edit.
    """
    store = KnowledgeStore.from_state(db)
    now = _now(db)
    matured: list[str] = []
    for ref in db.get("references", []):
        if ref.get("status") != "pending" or not ref.get("matures_at"):
            continue
        if now >= _parse_clock(str(ref["matures_at"])):
            ref["status"] = str(ref.get("mature_status", "completed"))
            ref["matured_at"] = _format_clock(now)
            matured.append(str(ref.get("reference_id")))

    auto_escalated: list[str] = []
    for case in db.get("cases", []):
        if case.get("status") == "resolved":
            case["sla_state"] = "closed"
            case["breach_hours"] = max(0, _hours_between(now, _parse_clock(str(case["due_at"]))))
            case["compensation_due"] = 0
            continue
        due = _parse_clock(str(case["due_at"]))
        late = max(0, _hours_between(now, due))
        case["breach_hours"] = late
        case["sla_state"] = "breached" if late > 0 else "within_sla"
        case["compensation_due"] = store.compensation(str(case["domain"]), late)
        if (
            auto_escalate
            and late > 0
            and case.get("auto_escalate", True)
            and not case.get("escalated", False)
        ):
            case["escalated"] = True
            case["status"] = "escalated"
            case["priority"] = "urgent"
            _append_note(
                db,
                case,
                f"Auto-escalated after SLA breach ({late}h late).",
                author="system",
            )
            auto_escalated.append(str(case.get("case_id")))

    return {
        "now": _format_clock(now),
        "session": _session(db),
        "matured_references": matured,
        "auto_escalated_cases": auto_escalated,
    }


def apply_clock(db: dict[str, Any], hours: int) -> dict[str, Any]:
    """Advance the deterministic environment clock by ``hours``."""
    if hours <= 0:
        raise ToolError("hours must be a positive integer")
    if hours > 24 * 30:
        raise ToolError("cannot advance the clock by more than 30 days in one step")
    now = _now(db)
    _set_now(db, now + timedelta(hours=hours))
    meta = db.setdefault("meta", {})
    meta["session"] = int(meta.get("session", 1)) + 1
    summary = refresh_state(db)
    summary["advanced_hours"] = hours
    return summary


def build_state_from_root(root: Path) -> dict[str, Any]:
    """Load a multi-session ``db.json`` and validate its shape."""
    path = root / "db.json"
    state: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    for key in ("meta", "customers", "references", "cases", "sla_rules"):
        if key not in state:
            raise ToolError(f"multi-session db {path} is missing {key!r}")
    return state


# --------------------------------------------------------------------------- #
# Tool argument models
# --------------------------------------------------------------------------- #
class CustomerArgs(BaseModel):
    customer_id: str = Field(description="Customer id, e.g. CUST-1001")


class CaseArgs(BaseModel):
    case_id: str = Field(description="Support case id, e.g. CASE-0004")


class ReferenceArgs(BaseModel):
    reference_id: str = Field(description="Transaction, order, bill or service-request id")


class ListCasesArgs(BaseModel):
    customer_id: str = Field(description="Customer id")


class OpenCaseArgs(BaseModel):
    customer_id: str = Field(description="Customer id")
    domain: Literal["mfs", "fcommerce", "bank", "telecom", "gov"] = Field(
        description="Owning domain of the disputed reference"
    )
    reference_id: str = Field(description="Disputed transaction/order/bill/service-request id")
    subject: str = Field(description="Short customer-visible subject")
    priority: Priority = Field(default="standard", description="standard or urgent")


class NoteArgs(BaseModel):
    case_id: str = Field(description="Support case id")
    note: str = Field(description="Internal note to persist across sessions")


class AdvanceClockArgs(BaseModel):
    hours: int = Field(description="Hours to advance, 1..720", ge=1, le=720)


class EscalateArgs(BaseModel):
    case_id: str = Field(description="Support case id")
    reason: str = Field(description="Why the case is being escalated")


class ResolveArgs(BaseModel):
    case_id: str = Field(description="Support case id")
    resolution: str = Field(description="Customer-visible resolution summary")
    compensate: bool = Field(
        default=False,
        description="Apply the policy's automatic late-resolution compensation if the SLA was breached",
    )


class CompensationArgs(BaseModel):
    case_id: str = Field(description="Support case id")
    amount: int = Field(description="Compensation amount in BDT", ge=1)
    reason: str = Field(description="Reason code, e.g. sla_breach")


class PersonaArgs(BaseModel):
    customer_id: str = Field(description="Customer id")
    address_form: AddressForm = Field(description="Address form used in this session")


# --------------------------------------------------------------------------- #
# Read tools
# --------------------------------------------------------------------------- #
@tool(
    READ,
    "lookup_customer",
    description="Look up a customer's cross-domain identity links and persona.",
    description_bn="গ্রাহকের ক্রস-ডোমেইন পরিচয় ও পার্সোনা দেখুন।",
    mutating=False,
)
def lookup_customer(db: dict[str, Any], args: CustomerArgs) -> dict[str, Any]:
    customer = _customer(db, args.customer_id)
    return {
        "customer_id": customer["customer_id"],
        "name": customer["name"],
        "phone": customer.get("phone"),
        "address_form": customer.get("address_form", "apni"),
        "persona": customer.get("persona", ""),
        "links": dict(customer.get("links", {})),
        "last_address_form": customer.get("last_address_form"),
    }


@tool(
    READ,
    "recall_ticket_memory",
    description=(
        "Recall everything persisted about a returning customer: persona, prior cases, "
        "notes, reference statuses and compensation ledger."
    ),
    description_bn=(
        "ফিরে আসা গ্রাহকের পার্সোনা, আগের কেস, নোট, রেফারেন্স স্ট্যাটাস ও ক্ষতিপূরণ লেজার মনে করুন।"
    ),
    mutating=False,
)
def recall_ticket_memory(db: dict[str, Any], args: CustomerArgs) -> dict[str, Any]:
    refresh_state(db)
    customer = _customer(db, args.customer_id)
    cases = sorted(
        (dict(case) for case in db.get("cases", []) if case.get("customer_id") == args.customer_id),
        key=lambda c: (str(c.get("created_at", "")), str(c.get("case_id", ""))),
    )
    refs = [
        dict(ref)
        for ref in db.get("references", [])
        if ref.get("customer_id") == args.customer_id
    ]
    last_contact = max(
        (str(case.get("updated_at", case.get("created_at", ""))) for case in cases),
        default=None,
    )
    return {
        "customer_id": customer["customer_id"],
        "name": customer["name"],
        "persona": customer.get("persona", ""),
        "address_form": customer.get("address_form", "apni"),
        "last_address_form": customer.get("last_address_form"),
        "last_contact_at": last_contact,
        "cases": cases,
        "references": refs,
        "ledger_total": _ledger_total(db, args.customer_id),
    }


@tool(
    READ,
    "get_case",
    description="Fetch one support case, including its persisted notes and SLA state.",
    description_bn="একটি সাপোর্ট কেসের নোট ও SLA অবস্থা দেখুন।",
    mutating=False,
)
def get_case(db: dict[str, Any], args: CaseArgs) -> dict[str, Any]:
    refresh_state(db)
    return _case_payload(_case(db, args.case_id))


@tool(
    READ,
    "list_cases",
    description="List all support cases for a customer, newest first.",
    description_bn="গ্রাহকের সব সাপোর্ট কেস নতুন থেকে পুরোনো ক্রমে দেখুন।",
    mutating=False,
)
def list_cases(db: dict[str, Any], args: ListCasesArgs) -> dict[str, Any]:
    refresh_state(db)
    _customer(db, args.customer_id)
    cases = [
        _case_payload(case)
        for case in db.get("cases", [])
        if case.get("customer_id") == args.customer_id
    ]
    cases.sort(key=lambda c: (str(c.get("created_at", "")), str(c.get("case_id", ""))), reverse=True)
    return {"customer_id": args.customer_id, "cases": cases, "count": len(cases)}


@tool(
    READ,
    "check_reference",
    description="Check the live status of a transaction, order, bill or government service request.",
    description_bn="লেনদেন, অর্ডার, বিল বা সরকারি সেবা অনুরোধের বর্তমান অবস্থা দেখুন।",
    mutating=False,
)
def check_reference(db: dict[str, Any], args: ReferenceArgs) -> dict[str, Any]:
    refresh_state(db)
    return dict(_reference(db, args.reference_id))


@tool(
    READ,
    "get_sla_status",
    description=(
        "Return the SLA clock for a case: due time, hours remaining (negative when breached), "
        "breach hours and the compensation currently due under policy."
    ),
    description_bn="কেসের SLA সময়সীমা, বাকি ঘণ্টা, ব্রিচ ও প্রাপ্য ক্ষতিপূরণ দেখুন।",
    mutating=False,
)
def get_sla_status(db: dict[str, Any], args: CaseArgs) -> dict[str, Any]:
    refresh_state(db)
    case = _case(db, args.case_id)
    now = _now(db)
    due = _parse_clock(str(case["due_at"]))
    return {
        "case_id": case["case_id"],
        "domain": case["domain"],
        "priority": case["priority"],
        "now": _format_clock(now),
        "due_at": case["due_at"],
        "hours_remaining": _hours_between(due, now),
        "breach_hours": int(case.get("breach_hours", 0)),
        "sla_state": case.get("sla_state", "within_sla"),
        "compensation_due": int(case.get("compensation_due", 0)),
        "status": case.get("status"),
    }


@tool(
    READ,
    "get_ledger",
    description="Return the compensation ledger for a customer.",
    description_bn="গ্রাহকের ক্ষতিপূরণ লেজার দেখুন।",
    mutating=False,
)
def get_ledger(db: dict[str, Any], args: CustomerArgs) -> dict[str, Any]:
    _customer(db, args.customer_id)
    entries = [
        dict(entry)
        for entry in db.get("ledger", [])
        if entry.get("customer_id") == args.customer_id
    ]
    return {"customer_id": args.customer_id, "entries": entries, "total": _ledger_total(db, args.customer_id)}


# --------------------------------------------------------------------------- #
# Write tools
# --------------------------------------------------------------------------- #
@tool(
    WRITE,
    "open_case",
    description=(
        "Open a persistent support case for a customer's reference. The SLA due time is "
        "derived from the knowledge store, not guessed by the agent."
    ),
    description_bn=(
        "গ্রাহকের রেফারেন্সের জন্য স্থায়ী সাপোর্ট কেস খুলুন। SLA সময় নলেজ স্টোর থেকে নির্ধারিত হয়।"
    ),
    mutating=True,
)
def open_case(db: dict[str, Any], args: OpenCaseArgs) -> dict[str, Any]:
    refresh_state(db)
    customer = _customer(db, args.customer_id)
    ref = _reference(db, args.reference_id)
    if ref.get("customer_id") != args.customer_id:
        raise ToolError(
            f"reference {args.reference_id} does not belong to customer {args.customer_id}"
        )
    if ref.get("domain") != args.domain:
        raise ToolError(
            f"reference {args.reference_id} belongs to {ref.get('domain')}, not {args.domain}"
        )
    for existing in db.get("cases", []):
        if (
            existing.get("reference_id") == args.reference_id
            and existing.get("status") != "resolved"
        ):
            raise ToolError(
                f"an open case already exists for {args.reference_id}: {existing.get('case_id')}"
            )
    store = KnowledgeStore.from_state(db)
    now = _now(db)
    sla_hours = store.sla_hours(args.domain, args.priority)
    case = {
        "case_id": _next_case_id(db),
        "customer_id": customer["customer_id"],
        "domain": args.domain,
        "reference_id": args.reference_id,
        "subject": args.subject,
        "priority": args.priority,
        "status": "open",
        "created_at": _format_clock(now),
        "updated_at": _format_clock(now),
        "due_at": _format_clock(now + timedelta(hours=sla_hours)),
        "sla_hours": sla_hours,
        "sla_state": "within_sla",
        "breach_hours": 0,
        "compensation_due": 0,
        "compensation_paid": 0,
        "escalated": False,
        "auto_escalate": True,
        "session": _session(db),
        "notes": [
            {
                "at": _format_clock(now),
                "session": _session(db),
                "author": "customer",
                "text": args.subject,
            }
        ],
        "resolution": "",
        "resolved_at": None,
    }
    db.setdefault("cases", []).append(case)
    customer["last_contact_at"] = _format_clock(now)
    refresh_state(db)
    return _case_payload(_case(db, case["case_id"]))


@tool(
    WRITE,
    "append_case_note",
    description="Persist an internal note on a case so a later session can recall it.",
    description_bn="পরবর্তী সেশনে মনে রাখার জন্য কেসে অভ্যন্তরীণ নোট সংরক্ষণ করুন।",
    mutating=True,
)
def append_case_note(db: dict[str, Any], args: NoteArgs) -> dict[str, Any]:
    case = _case(db, args.case_id)
    if case.get("status") == "resolved":
        raise ToolError(f"case {args.case_id} is already resolved")
    _append_note(db, case, args.note)
    return _case_payload(case)


@tool(
    WRITE,
    "advance_clock",
    description=(
        "Advance the deterministic environment clock. Used by the benchmark harness to model "
        "a customer returning after 24/48/72 hours; it updates SLA and pending-reference states."
    ),
    description_bn=(
        "নির্ণায়ক পরিবেশ-ঘড়ি এগিয়ে নিন। ২৪/৪৮/৭২ ঘণ্টা পর ফিরে আসা গ্রাহকের SLA ও পেন্ডিং রেফারেন্স আপডেট করে।"
    ),
    mutating=True,
)
def advance_clock(db: dict[str, Any], args: AdvanceClockArgs) -> dict[str, Any]:
    return apply_clock(db, args.hours)


@tool(
    WRITE,
    "escalate_case",
    description="Escalate an open case after confirming the SLA breach.",
    description_bn="SLA ব্রিচ নিশ্চিত করার পর খোলা কেস এস্কেলেট করুন।",
    mutating=True,
)
def escalate_case(db: dict[str, Any], args: EscalateArgs) -> dict[str, Any]:
    case = _case(db, args.case_id)
    if case.get("status") == "resolved":
        raise ToolError(f"case {args.case_id} is already resolved")
    if case.get("status") == "escalated":
        # Auto-escalation may have already fired when the clock advanced.  A
        # second explicit escalation is an idempotent confirmation, not an error.
        _append_note(db, case, f"Escalation confirmed: {args.reason}")
        refresh_state(db)
        return _case_payload(case)
    case["status"] = "escalated"
    case["escalated"] = True
    case["priority"] = "urgent"
    _append_note(db, case, f"Escalated: {args.reason}")
    refresh_state(db)
    return _case_payload(case)


@tool(
    WRITE,
    "resolve_case",
    description=(
        "Resolve a case. When ``compensate`` is true and the SLA was breached, the exact "
        "late-resolution compensation from the knowledge store is credited to the ledger."
    ),
    description_bn=(
        "কেস সমাধান করুন। SLA ব্রিচ হলে ``compensate`` সত্য হলে নলেজ স্টোরের নিয়মে ক্ষতিপূরণ লেজারে যোগ হবে।"
    ),
    mutating=True,
)
def resolve_case(db: dict[str, Any], args: ResolveArgs) -> dict[str, Any]:
    refresh_state(db)
    case = _case(db, args.case_id)
    if case.get("status") == "resolved":
        raise ToolError(f"case {args.case_id} is already resolved")
    store = KnowledgeStore.from_state(db)
    late = int(case.get("breach_hours", 0))
    compensation = store.compensation(str(case["domain"]), late) if args.compensate else 0
    if compensation > 0:
        db.setdefault("ledger", []).append(
            {
                "entry_id": f"COMP-{len(db.get('ledger', [])) + 1:04d}",
                "customer_id": case["customer_id"],
                "case_id": case["case_id"],
                "amount": compensation,
                "reason": "sla_late_resolution",
                "at": str(db.get("meta", {}).get("now")),
            }
        )
        case["compensation_paid"] = int(case.get("compensation_paid", 0)) + compensation
    case["status"] = "resolved"
    case["sla_state"] = "closed"
    case["resolution"] = args.resolution
    case["resolved_at"] = str(db.get("meta", {}).get("now"))
    _append_note(
        db,
        case,
        f"Resolved: {args.resolution} (compensation={compensation} BDT).",
    )
    refresh_state(db)
    return _case_payload(case)


@tool(
    WRITE,
    "issue_compensation",
    description=(
        "Issue an explicit late-resolution compensation after an SLA breach. Government "
        "cases are not eligible; the policy cap is enforced."
    ),
    description_bn=(
        "SLA ব্রিচের পর স্পষ্ট ক্ষতিপূরণ দিন। সরকারি কেসে প্রযোজ্য নয়; নীতির সীমা প্রয়োগ হয়।"
    ),
    mutating=True,
)
def issue_compensation(db: dict[str, Any], args: CompensationArgs) -> dict[str, Any]:
    refresh_state(db)
    case = _case(db, args.case_id)
    if case.get("domain") == "gov":
        raise ToolError("government service cases are not eligible for compensation")
    if case.get("status") == "resolved":
        raise ToolError(f"case {args.case_id} is already resolved")
    late = int(case.get("breach_hours", 0))
    if late <= 0:
        raise ToolError("compensation requires a confirmed SLA breach")
    store = KnowledgeStore.from_state(db)
    rule = store.rule_for(str(case["domain"]))
    already = int(case.get("compensation_paid", 0))
    remaining = max(0, rule.compensation_cap - already)
    if args.amount > remaining:
        raise ToolError(
            f"compensation {args.amount} exceeds the remaining policy cap {remaining} for {case['domain']}"
        )
    db.setdefault("ledger", []).append(
        {
            "entry_id": f"COMP-{len(db.get('ledger', [])) + 1:04d}",
            "customer_id": case["customer_id"],
            "case_id": case["case_id"],
            "amount": args.amount,
            "reason": args.reason,
            "at": str(db.get("meta", {}).get("now")),
        }
    )
    case["compensation_paid"] = already + args.amount
    _append_note(db, case, f"Compensation {args.amount} BDT issued: {args.reason}")
    return _case_payload(case)


@tool(
    WRITE,
    "record_persona",
    description=(
        "Record the address form the agent actually used. This makes cross-session persona "
        "consistency part of the executable state, not just a prose metric."
    ),
    description_bn=(
        "এজেন্ট যে সম্বোধন-রূপ ব্যবহার করেছে তা সংরক্ষণ করুন। এতে সেশন-জুড়ে পার্সোনা ধারাবাহিকতা যাচাইযোগ্য হয়।"
    ),
    mutating=True,
)
def record_persona(db: dict[str, Any], args: PersonaArgs) -> dict[str, Any]:
    customer = _customer(db, args.customer_id)
    history = customer.setdefault("persona_history", [])
    history.append(
        {
            "session": _session(db),
            "at": str(db.get("meta", {}).get("now")),
            "address_form": args.address_form,
        }
    )
    customer["last_address_form"] = args.address_form
    return {
        "customer_id": customer["customer_id"],
        "last_address_form": args.address_form,
        "history": history,
    }


TOOLS.update(READ)
TOOLS.update(WRITE)


# --------------------------------------------------------------------------- #
# Public controller
# --------------------------------------------------------------------------- #
@dataclass
class EnvironmentController:
    """Stateful facade over the deterministic multi-session environment.

    The CLI, tests and enterprise SDK can use this class directly; the agent
    sees the same operations as ``ToolSpec`` functions.
    """

    state: dict[str, Any]

    @classmethod
    def from_root(cls, root: Path) -> EnvironmentController:
        return cls(build_state_from_root(root))

    @classmethod
    def from_domain(cls, domain: Any) -> EnvironmentController:
        return cls(domain.fresh_db())

    def advance_clock(self, hours: int) -> dict[str, Any]:
        return apply_clock(self.state, hours)

    def open_case(self, **kwargs: Any) -> dict[str, Any]:
        return open_case(self.state, OpenCaseArgs(**kwargs))

    def recall(self, customer_id: str) -> dict[str, Any]:
        return recall_ticket_memory(self.state, CustomerArgs(customer_id=customer_id))

    def sla_status(self, case_id: str) -> dict[str, Any]:
        return get_sla_status(self.state, CaseArgs(case_id=case_id))

    def resolve(self, **kwargs: Any) -> dict[str, Any]:
        return resolve_case(self.state, ResolveArgs(**kwargs))

    def hash(self) -> str:
        return db_hash(self.state)

    def fingerprint(self) -> str:
        return canonical_json(self.state)
