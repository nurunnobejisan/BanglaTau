"""Multi-session longitudinal simulation engine (BanglaTau-Chrono).

Simulates persistent databases across elapsed simulated days with async event
queues (pending bank/MFS settlement, courier transit, dispute SLA timers) while
resetting the agent's ephemeral chat context between customer sessions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from banglatau.agent import MockAgent
from banglatau.conditions import Condition, get_condition
from banglatau.domain_api import ToolError, ToolSpec
from banglatau.domains import Domain
from banglatau.hashing import db_hash
from banglatau.schema import ExpectedAction, Task
from banglatau.scoring import ScoreResult, ToolCall, match_required_outputs
from banglatau.simulator import MockUserSimulator

__all__ = [
    "ChronoRunResult",
    "advance_clock",
    "execute_chrono_actions",
    "fire_due_events",
    "run_chrono_episode",
]


def advance_clock(db: dict[str, Any], base_date_str: str, day_offset: int) -> str:
    """Advance ``db['meta']['today']`` deterministically by ``day_offset`` days."""
    base = date.fromisoformat(base_date_str)
    new_date = (base + timedelta(days=day_offset)).isoformat()
    db.setdefault("meta", {})["today"] = new_date
    return new_date


def _apply_chrono_event(db: dict[str, Any], domain_tools: dict[str, ToolSpec], ev: dict[str, Any]) -> None:
    """Apply an async event either via a declared mutation/tool or built-in op."""
    kind = str(ev.get("op", ev.get("tool", "")))
    args = dict(ev.get("args") or {})
    if kind in domain_tools:
        spec = domain_tools[kind]
        parsed = spec.args_model.model_validate(args)
        spec.fn(db, parsed)
        return
    if kind == "credit_wallet":
        phone = str(args["phone"])
        amount = int(args["amount"])
        for acc in db.get("accounts", []):
            if acc.get("phone") == phone:
                acc["balance"] = int(acc.get("balance", 0)) + amount
                return
        raise ToolError(f"chrono credit_wallet: unknown phone {phone}")
    if kind == "set_parcel_status":
        pid = str(args["parcel_id"])
        status = str(args["status"])
        for p in db.get("parcels", []):
            if p.get("parcel_id") == pid:
                p["status"] = status
                return
        raise ToolError(f"chrono set_parcel_status: unknown parcel {pid}")
    if kind == "set_order_status":
        oid = str(args["order_id"])
        status = str(args["status"])
        for o in db.get("orders", []):
            if o.get("order_id") == oid:
                o["status"] = status
                if status == "delivered":
                    o["delivered_at"] = db.get("meta", {}).get("today", "2026-11-30")
                return
        raise ToolError(f"chrono set_order_status: unknown order {oid}")
    if kind == "set_meter_balance":
        mid = str(args["meter_id"])
        delta = int(args.get("delta_bdt", 0))
        for m in db.get("meters", []):
            if m.get("meter_id") == mid:
                m["balance_bdt"] = int(m.get("balance_bdt", 0)) + delta
                return
        raise ToolError(f"chrono set_meter_balance: unknown meter {mid}")
    raise ToolError(f"unknown chrono event operation: {kind!r}")


def fire_due_events(
    db: dict[str, Any],
    domain_tools: dict[str, ToolSpec],
    events: list[dict[str, Any]],
    fired_ids: set[str],
    current_day: int,
) -> list[str]:
    """Execute any queued async events whose ``trigger_day <= current_day``."""
    triggered: list[str] = []
    for ev in sorted(events, key=lambda e: int(e.get("trigger_day", 0))):
        ev_id = str(ev.get("event_id", ""))
        trig = int(ev.get("trigger_day", 0))
        if ev_id in fired_ids or trig > current_day:
            continue
        _apply_chrono_event(db, domain_tools, ev)
        fired_ids.add(ev_id)
        triggered.append(ev_id)
    return triggered


def execute_chrono_actions(
    task: Task, domain: Domain
) -> tuple[dict[str, Any], list[dict[str, Any]], str | None]:
    """Deterministically replay a multi-session Chrono task across simulated days."""
    db = domain.fresh_db()
    base_today = str(db.get("meta", {}).get("today", "2026-11-28"))
    fired: set[str] = set()
    outputs: list[dict[str, Any]] = []

    try:
        for sess in sorted(task.chrono_sessions, key=lambda s: int(s.get("session_index", 0))):
            day_offset = int(sess.get("day_offset", 0))
            advance_clock(db, base_today, day_offset)
            newly_fired = fire_due_events(db, domain.tools, task.chrono_events, fired, day_offset)
            if newly_fired:
                outputs.append({"day": day_offset, "events_fired": newly_fired})
            for act in sess.get("expected_actions") or []:
                tname = str(act["tool"])
                targs = dict(act.get("args") or {})
                spec = domain.tools.get(tname)
                if spec is None:
                    return db, outputs, f"unknown chrono tool {tname!r}"
                parsed = spec.args_model.model_validate(targs)
                res = spec.fn(db, parsed)
                outputs.append({"day": day_offset, "tool": tname, "args": targs, "result": res})
    except Exception as exc:
        return db, outputs, str(exc)
    return db, outputs, None


@dataclass
class ChronoRunResult:
    task_id: str
    score: ScoreResult
    session_transcripts: list[list[dict[str, str]]] = field(default_factory=list)
    events_fired: list[str] = field(default_factory=list)
    context_wiped_between_sessions: bool = True


def run_chrono_episode(
    task: Task,
    domain: Domain,
    condition: Condition | None = None,
    *,
    agent_factory: Any = None,
) -> ChronoRunResult:
    """Execute all sessions of a Chrono task with context resets between sessions."""
    cond = condition or get_condition("C2")
    db = domain.fresh_db()
    base_today = str(db.get("meta", {}).get("today", "2026-11-28"))
    fired: set[str] = set()
    all_fired: list[str] = []
    all_calls: list[ToolCall] = []
    agent_texts: list[str] = []
    session_transcripts: list[list[dict[str, str]]] = []
    forbidden = set(task.forbidden_actions)

    for sess in sorted(task.chrono_sessions, key=lambda s: int(s.get("session_index", 0))):
        day_offset = int(sess.get("day_offset", 0))
        advance_clock(db, base_today, day_offset)
        all_fired.extend(fire_due_events(db, domain.tools, task.chrono_events, fired, day_offset))

        sess_req = list(sess.get("required_outputs") or task.required_outputs)
        sess_task = task.model_copy(
            update={
                "expected_actions": [
                    a if isinstance(a, ExpectedAction) else ExpectedAction(**a)
                    for a in (sess.get("expected_actions") or [])
                ],
                "required_outputs": sess_req,
            }
        )
        # Fresh ephemeral agent & context per session: persistence exists ONLY in DB!
        agent = agent_factory() if agent_factory else MockAgent(mode="perfect", language=cond.user_dialogue)
        agent.reset(sess_task)
        sim = MockUserSimulator()
        from banglatau.runner import _profile_for

        sim.reset(sess_task, _profile_for(sess_task, cond))
        transcript: list[dict[str, str]] = [{"role": "user", "content": sim.respond([])}]
        reply = agent.act(transcript)
        if reply.content:
            transcript.append({"role": "assistant", "content": reply.content})
            agent_texts.append(reply.content)
        for call in reply.tool_calls:
            spec = domain.tools.get(call["name"])
            if spec is None:
                all_calls.append(ToolCall(name=call["name"], args=call["args"], error="unknown tool"))
                continue
            parsed = spec.args_model.model_validate(call["args"])
            res = spec.fn(db, parsed)
            all_calls.append(ToolCall(name=call["name"], args=call["args"], result=res))
            transcript.append({"role": "tool", "name": call["name"], "content": json.dumps(res)})
        follow = agent.act(transcript)
        if follow.content:
            transcript.append({"role": "assistant", "content": follow.content})
            agent_texts.append(follow.content)
        session_transcripts.append(transcript)

    actual_hash = db_hash(db)
    db_match = actual_hash == task.final_db_hash
    missing = match_required_outputs(task.required_outputs, "\n".join(agent_texts))
    outputs_ok = not missing
    forb_called = sorted({c.name for c in all_calls if c.name in forbidden})
    reward = int(db_match and outputs_ok and not forb_called)
    score = ScoreResult(
        task_id=task.id,
        reward=reward,
        db_match=db_match,
        outputs_ok=outputs_ok,
        forbidden_called=forb_called,
        missing_outputs=missing,
        failure_labels=[],
        detail={
            "chrono_sessions": len(task.chrono_sessions),
            "events_fired": all_fired,
            "final_db_hash": actual_hash,
        },
    )
    return ChronoRunResult(
        task_id=task.id,
        score=score,
        session_transcripts=session_transcripts,
        events_fired=all_fired,
    )
