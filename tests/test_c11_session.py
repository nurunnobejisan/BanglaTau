"""C11 multi-session tests: advance_clock, SLA, ticket memory, persona."""

from __future__ import annotations

from banglatau.core.session import (
    TOOLS,
    EnvironmentController,
    PersonaArgs,
)
from banglatau.domains import load_domain
from banglatau.oracle import replay
from banglatau.schema import load_tasks


def _controller() -> EnvironmentController:
    domain = load_domain("multi_session")
    return EnvironmentController.from_domain(domain)


def test_c11_has_80_oracle_verified_multi_session_tasks() -> None:
    domain = load_domain("multi_session")
    tasks = load_tasks("multi_session")
    assert len(tasks) == 80
    assert all(len(t.sessions) >= 2 for t in tasks)
    assert all(replay(t, domain).ok for t in tasks)
    # 16 per underlying domain
    ids = [t.id for t in tasks]
    assert ids[0] == "multi_session-0001"
    assert ids[-1] == "multi_session-0080"


def test_advance_clock_is_deterministic_and_applies_hours() -> None:
    c = _controller()
    start = c.state["meta"]["now"]
    r1 = c.advance_clock(24)
    now = c.state["meta"]["now"]
    # same start + 24h -> same result
    c2 = _controller()
    r2 = c2.advance_clock(24)
    assert r1 == r2
    assert c2.state["meta"]["now"] == now
    assert now != start
    assert c.state["meta"]["now"] == now


def test_advance_clock_rejects_negative() -> None:
    c = _controller()
    try:
        c.advance_clock(-1)
    except Exception:
        return
    raise AssertionError("negative hours must raise")


def test_open_case_recall_ticket_memory_and_persona() -> None:
    c = _controller()
    customer = c.state["customers"][0]["customer_id"]
    opened = c.open_case(
        customer_id=customer,
        domain="mfs",
        reference_id="TXN-1001",
        subject="late MFS transfer",
        priority="standard",
    )
    case_id = opened["case_id"]
    assert case_id
    recalled = c.recall(customer)
    assert any(case["case_id"] == case_id for case in recalled["cases"])
    TOOLS["record_persona"].fn(c.state, PersonaArgs(customer_id=customer, address_form="tui"))
    assert c.state["customers"][0].get("last_address_form") == "tui" or any(
        h["address_form"] == "tui" for h in c.state["customers"][0].get("persona_history", [])
    )


def test_sla_auto_escalation_after_clock_advance() -> None:
    c = _controller()
    customer = c.state["customers"][0]["customer_id"]
    opened = c.open_case(
        customer_id=customer,
        domain="mfs",
        reference_id="TXN-1001",
        subject="sla test",
        priority="standard",
    )
    case_id = opened["case_id"]
    before = c.sla_status(case_id)
    assert before["sla_state"] in ("within_sla", "warning", "breached") or before["hours_remaining"] >= 0
    c.advance_clock(72)  # beyond MFS 48h
    status = c.sla_status(case_id)
    assert status["case_id"] == case_id
    case = next(x for x in c.state["cases"] if x["case_id"] == case_id)
    assert case["status"] == "escalated" or case.get("escalated") is True
