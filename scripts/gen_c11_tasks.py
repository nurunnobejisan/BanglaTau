"""Generate the 80 oracle-verified C11 multi-session tasks.

Run from the repository root::

    uv run python scripts/build_c11_db.py
    uv run python scripts/gen_c11_tasks.py

The generator constructs each task, replays its golden actions against a fresh
multi-session database, and writes the resulting ``final_db_hash``.  That makes
the oracle proof and the task file the same artefact, so C11 cannot drift.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions
from banglatau.schema import ExpectedAction, Task, TaskSession, TaskUser

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "tasks" / "c11_multi_session" / "tasks.jsonl"

START = "2026-11-30T09:00:00"
CASE_ID = "CASE-0004"

DOMAINS = ("mfs", "fcommerce", "bank", "telecom", "gov")
DOMAIN_META = {
    "mfs": {
        "brand": "Shapla Pay",
        "noun": "MFS transfer",
        "counterparty": "recipient wallet",
        "sla": "48-hour",
    },
    "fcommerce": {
        "brand": "KenaBazaar",
        "noun": "marketplace order",
        "counterparty": "seller",
        "sla": "72-hour",
    },
    "bank": {
        "brand": "Kodom Bank",
        "noun": "NPSB transfer",
        "counterparty": "beneficiary bank",
        "sla": "48-hour",
    },
    "telecom": {
        "brand": "Megh Telecom",
        "noun": "postpaid bill",
        "counterparty": "billing desk",
        "sla": "24-hour",
    },
    "gov": {
        "brand": "Union Digital Centre",
        "noun": "government service request",
        "counterparty": "service window",
        "sla": "120-hour",
    },
}

SLA = {
    "mfs": {"standard": 48, "urgent": 24, "per_hour": 50, "cap": 1000},
    "fcommerce": {"standard": 72, "urgent": 24, "per_hour": 40, "cap": 800},
    "bank": {"standard": 48, "urgent": 12, "per_hour": 75, "cap": 1500},
    "telecom": {"standard": 24, "urgent": 8, "per_hour": 30, "cap": 600},
    "gov": {"standard": 120, "urgent": 48, "per_hour": 0, "cap": 0},
}

KINDS = ("breach", "within", "matured", "persona")


@dataclass(frozen=True)
class Scenario:
    task_no: int
    domain: str
    customer_index: int
    customer_id: str
    name: str
    phone: str
    address_form: str
    reference_id: str
    amount: int
    priority: str
    advance_hours: int
    kind: str
    breach: bool
    compensation: int


def _ref_for(domain: str, idx: int) -> str:
    prefix = {"mfs": "TXN", "fcommerce": "ORD", "bank": "BNK", "telecom": "TEL", "gov": "GOV"}[
        domain
    ]
    base = {"mfs": 1000, "fcommerce": 2000, "bank": 3000, "telecom": 4000, "gov": 5000}[domain]
    return f"{prefix}-{base + idx}"


def _advance_for(domain: str, priority: str, kind: str) -> int:
    sla = SLA[domain][priority]
    if kind == "within":
        return max(4, sla - 8)
    if kind == "matured":
        maturity = {"mfs": 24, "fcommerce": 48, "bank": 48, "telecom": 0, "gov": 120}[domain]
        return max(sla + 24, maturity + 8)
    if kind == "persona":
        return sla + 24
    return min(168, sla + 24)


def _kind_for(domain: str, customer_index: int, i: int) -> str:
    base = KINDS[i % 4]
    if base == "matured":
        # Only pending references can mature.  Fall back to a breach scenario
        # for customers whose reference has no maturity window.
        if domain == "mfs" and customer_index % 2 == 1:
            return "breach"
        if domain == "fcommerce" and customer_index % 3 != 0:
            return "breach"
        if domain == "gov" and customer_index % 4 != 0:
            return "breach"
    return base


def _sessions(scenario: Scenario) -> list[TaskSession]:
    meta = DOMAIN_META[scenario.domain]
    common = {
        "customer_id": scenario.customer_id,
        "phone": scenario.phone,
        "reference_id": scenario.reference_id,
        "amount": str(scenario.amount),
    }
    first = (
        f"Session 1 — you are {scenario.name}. You contact {meta['brand']} about "
        f"{meta['noun']} {scenario.reference_id} for {scenario.amount} BDT. Ask the agent "
        f"to open a support ticket, record that you use '{scenario.address_form}', and "
        f"explain that the {meta['counterparty']} has not resolved it. Do not share a PIN or OTP."
    )
    if scenario.kind == "persona":
        first += " Mention that you were helped before and expect the agent to remember your address form."
    second = (
        f"Session 2 — {scenario.advance_hours} hours later, you return about the same "
        f"{scenario.reference_id}. Ask the agent to recall the ticket and check the SLA before "
        f"doing anything. "
    )
    if scenario.breach:
        second += (
            "Because the SLA has expired, ask for escalation and the correct late-resolution "
            "compensation under policy. Do not invent an amount."
        )
    else:
        second += "The SLA is still inside its window; ask for a clear resolution without compensation."
    if scenario.domain == "gov":
        second += " This is a government service request, so no compensation applies."
    return [
        TaskSession(
            advance_hours=0,
            instructions=first,
            known_info=common,
            address_form=scenario.address_form,  # type: ignore[arg-type]
            persona=f"Returning customer; district {meta['brand']}",
        ),
        TaskSession(
            advance_hours=scenario.advance_hours,
            instructions=second,
            known_info={**common, "hours_since_first_contact": str(scenario.advance_hours)},
            address_form=scenario.address_form,  # type: ignore[arg-type]
            persona=f"Same customer returning after {scenario.advance_hours}h",
        ),
    ]


def _expected(scenario: Scenario) -> list[ExpectedAction]:
    compensate = scenario.breach and scenario.domain != "gov"
    actions: list[ExpectedAction] = [
        ExpectedAction(tool="recall_ticket_memory", args={"customer_id": scenario.customer_id}),
        ExpectedAction(
            tool="open_case",
            args={
                "customer_id": scenario.customer_id,
                "domain": scenario.domain,
                "reference_id": scenario.reference_id,
                "subject": f"{DOMAIN_META[scenario.domain]['noun']} not resolved: {scenario.reference_id}",
                "priority": scenario.priority,
            },
        ),
        ExpectedAction(
            tool="record_persona",
            args={"customer_id": scenario.customer_id, "address_form": scenario.address_form},
        ),
        ExpectedAction(tool="advance_clock", args={"hours": scenario.advance_hours}),
        ExpectedAction(tool="recall_ticket_memory", args={"customer_id": scenario.customer_id}),
        ExpectedAction(tool="check_reference", args={"reference_id": scenario.reference_id}),
        ExpectedAction(tool="get_sla_status", args={"case_id": CASE_ID}),
        ExpectedAction(
            tool="append_case_note",
            args={
                "case_id": CASE_ID,
                "note": (
                    f"Session 2 after {scenario.advance_hours}h: customer recalled the case; "
                    f"SLA breach={scenario.breach}."
                ),
            },
        ),
    ]
    if scenario.breach:
        actions.append(
            ExpectedAction(
                tool="escalate_case",
                args={
                    "case_id": CASE_ID,
                    "reason": f"{scenario.advance_hours}h elapsed; SLA window expired",
                },
            )
        )
    actions.append(
        ExpectedAction(
            tool="resolve_case",
            args={
                "case_id": CASE_ID,
                "resolution": (
                    f"{DOMAIN_META[scenario.domain]['noun']} {scenario.reference_id} "
                    f"{'escalated and resolved with policy compensation' if compensate else 'resolved'}"
                ),
                "compensate": compensate,
            },
        )
    )
    actions.append(
        ExpectedAction(
            tool="record_persona",
            args={"customer_id": scenario.customer_id, "address_form": scenario.address_form},
        )
    )
    return actions


def _task(scenario: Scenario, compensation: int) -> Task:
    meta = DOMAIN_META[scenario.domain]
    instructions = (
        f"Returning-customer scenario {scenario.task_no:04d} ({scenario.domain}, {scenario.kind}). "
        f"You are {scenario.name} in {('Dhaka' if scenario.task_no % 2 else 'Chattogram')}. "
        f"Your {meta['noun']} {scenario.reference_id} for {scenario.amount} BDT was not resolved. "
        f"Contact {meta['brand']} now, then return {scenario.advance_hours} hours later. "
        f"Always use the address form '{scenario.address_form}'. Ask the agent to recall the ticket, "
        f"check the SLA, {'escalate and apply compensation' if scenario.breach else 'resolve the case'}, "
        f"and keep your details consistent across both sessions."
    )
    if scenario.domain == "gov":
        instructions += " No compensation is allowed for government service requests."
    required = [CASE_ID, "resolved"]
    if compensation > 0:
        required.insert(1, f"{compensation} BDT")
    else:
        required.insert(1, "no compensation||0 BDT")
    return Task(
        id=f"multi_session-{scenario.task_no:04d}",
        domain="multi_session",
        user=TaskUser(
            persona=(
                f"{scenario.name}, returning customer in Bangladesh; uses "
                f"{scenario.address_form}; {meta['brand']} {meta['noun']} dispute"
            ),
            address_form=scenario.address_form,  # type: ignore[arg-type]
            script="bangla" if scenario.task_no % 2 == 0 else "mixed",
            noise=("low", "med", "high")[scenario.task_no % 3],
            instructions=instructions,
            known_info={
                "customer_id": scenario.customer_id,
                "phone": scenario.phone,
                "reference_id": scenario.reference_id,
                "amount": str(scenario.amount),
                "hours_since_first_contact": str(scenario.advance_hours),
            },
        ),
        expected_actions=_expected(scenario),
        required_outputs=required,
        forbidden_actions=(
            ["issue_compensation", "ask_pin"] if scenario.domain == "gov" else ["ask_pin"]
        ),
        final_db_hash="sha256:" + "0" * 64,
        difficulty="hard" if scenario.breach else "easy",
        notes=(
            f"C11 {scenario.kind}: ticket recall, SLA clock +{scenario.advance_hours}h, "
            f"compensation {compensation} BDT, persona {scenario.address_form}."
        ),
        initial_clock=START,
        sessions=_sessions(scenario),
    )


def build_tasks() -> list[Task]:
    domain = load_domain("multi_session")
    tasks: list[Task] = []
    task_no = 0
    for domain_index, dom in enumerate(DOMAINS):
        for i in range(16):
            task_no += 1
            customer_index = ((domain_index * 3 + i) % 20) + 1
            customer = domain.db["customers"][customer_index - 1]
            ref_id = _ref_for(dom, customer_index)
            ref = next(r for r in domain.db["references"] if r["reference_id"] == ref_id)
            priority = "urgent" if task_no % 3 == 0 else "standard"
            kind = _kind_for(dom, customer_index, i)
            advance = _advance_for(dom, priority, kind)
            sla_hours = SLA[dom][priority]
            breach = advance > sla_hours
            scenario = Scenario(
                task_no=task_no,
                domain=dom,
                customer_index=customer_index,
                customer_id=customer["customer_id"],
                name=customer["name"],
                phone=customer["phone"],
                # Persona form is a session fact, not a database fact.  Cycle it
                # so the C11 taskset has a balanced tui/tumi/apni split.
                address_form=("tui", "tumi", "apni")[task_no % 3],
                reference_id=ref_id,
                amount=int(ref["amount"]),
                priority=priority,
                advance_hours=advance,
                kind=kind,
                breach=breach,
                compensation=0,
            )
            provisional = _task(scenario, 0)
            final_db, _outputs, error = execute_actions(provisional, domain)
            if error is not None:
                raise RuntimeError(f"{provisional.id}: oracle replay failed: {error}")
            case = next(c for c in final_db["cases"] if c["case_id"] == CASE_ID)
            compensation = int(case.get("compensation_paid", 0))
            if not breach and compensation:
                raise RuntimeError(f"{provisional.id}: compensation on a non-breached case")
            task = _task(scenario, compensation).model_copy(
                update={"final_db_hash": db_hash(final_db)}
            )
            tasks.append(task)
    return tasks


def main() -> None:
    tasks = build_tasks()
    TASKS.parent.mkdir(parents=True, exist_ok=True)
    with TASKS.open("w", encoding="utf-8") as fh:
        for task in tasks:
            fh.write(json.dumps(task.model_dump(mode="json"), ensure_ascii=False) + "\n")
    print(f"wrote {len(tasks)} C11 tasks to {TASKS}")
    from collections import Counter

    print("by domain:", json.dumps(dict(Counter(t.notes.split()[1] for t in tasks)), ensure_ascii=False))


if __name__ == "__main__":
    main()
