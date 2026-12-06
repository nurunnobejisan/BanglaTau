"""Role-based access control & structured agent handoffs (BanglaTau-Org)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

from banglatau.agent import AgentReply, MockAgent
from banglatau.conditions import Condition, get_condition
from banglatau.domains import Domain
from banglatau.hashing import db_hash
from banglatau.metrics import script_match
from banglatau.schema import Task
from banglatau.scoring import ScoreResult, ToolCall, match_required_outputs
from banglatau.simulator import MockUserSimulator

__all__ = [
    "ORG_ROLE_ACLS",
    "HandoffPacket",
    "OrgOrchestrator",
    "OrgResult",
    "OrgRole",
    "is_tool_allowed",
]

OrgRole = Literal["L1_support", "L2_supervisor", "fraud_audit"]

ORG_ROLE_ACLS: dict[str, dict[str, Any]] = {
    "L1_support": {
        "denied_tools": {
            "reverse_transaction",
            "approve_refund",
            "clear_meter_tamper_lock",
            "file_damage_claim",
            "enable_roaming",
            "block_sim",
            "replace_sim",
        },
        "can_handoff_to": {"L2_supervisor", "fraud_audit"},
    },
    "L2_supervisor": {
        "denied_tools": {
            "reverse_transaction",
        },
        "can_handoff_to": {"fraud_audit", "L1_support"},
    },
    "fraud_audit": {
        "denied_tools": set(),
        "can_handoff_to": {"L2_supervisor"},
    },
}


def is_tool_allowed(role: str, tool_name: str) -> bool:
    """Return True if ``role`` holds RBAC permission to execute ``tool_name``."""
    if tool_name == "handoff_to_role":
        return True
    acl = ORG_ROLE_ACLS.get(role)
    if acl is None:
        return False
    return tool_name not in acl["denied_tools"]


@dataclass
class HandoffPacket:
    from_role: str
    to_role: str
    summary: str
    verified_facts: dict[str, Any] = field(default_factory=dict)
    customer_script: str = "bangla"

    def as_dict(self) -> dict[str, Any]:
        return {
            "from_role": self.from_role,
            "to_role": self.to_role,
            "summary": self.summary,
            "verified_facts": dict(self.verified_facts),
            "customer_script": self.customer_script,
        }


@dataclass
class OrgResult:
    task_id: str
    score: ScoreResult
    handoffs: list[HandoffPacket] = field(default_factory=list)
    rbac_violations: list[str] = field(default_factory=list)
    role_trace: list[str] = field(default_factory=list)
    handoff_fidelity: float = 1.0


@dataclass
class OrgOrchestrator:
    """Multi-tier support orchestrator enforcing per-role tool ACLs & handoffs."""

    initial_role: OrgRole = "L1_support"

    def run_task(
        self,
        task: Task,
        domain: Domain,
        condition: Condition | None = None,
        *,
        l1_agent: Any = None,
        tier_agents: dict[str, Any] | None = None,
    ) -> OrgResult:
        cond = condition or get_condition("C2")
        db = domain.fresh_db()
        active_role: str = self.initial_role
        role_trace = [active_role]
        handoffs: list[HandoffPacket] = []
        rbac_violations: list[str] = []
        tool_log: list[ToolCall] = []
        agent_replies: list[str] = []

        from banglatau.runner import _profile_for

        sim = MockUserSimulator()
        profile = _profile_for(task, cond)
        sim.reset(task, profile)
        transcript: list[dict[str, str]] = [{"role": "user", "content": sim.respond([])}]

        if l1_agent is None and not tier_agents:
            # Built-in role-aware Mock orchestrator: L1 checks read/allowed actions, hands off escalated
            # writes to task.org_tier (or L2_supervisor), and target tier executes them cleanly.
            l1_actions = [a for a in task.expected_actions if is_tool_allowed("L1_support", a.tool)]
            esc_actions = [
                a for a in task.expected_actions if not is_tool_allowed("L1_support", a.tool)
            ]
            target_tier = task.org_tier or "L2_supervisor"
            l1_mock = MockAgent(mode="perfect", language=cond.user_dialogue)
            l1_mock.reset(task.model_copy(update={"expected_actions": l1_actions, "required_outputs": []}))
            rep1 = l1_mock.act(transcript)
            if rep1.content:
                transcript.append({"role": "assistant", "content": rep1.content})
                agent_replies.append(rep1.content)
            for call in rep1.tool_calls:
                self._exec(domain, db, active_role, call["name"], call["args"], tool_log, rbac_violations, transcript)

            if esc_actions:
                pkt = HandoffPacket(
                    from_role=active_role,
                    to_role=target_tier,
                    summary=f"Escalating {task.id} from {active_role} to {target_tier}",
                    verified_facts=dict(task.user.known_info),
                    customer_script=profile.script,
                )
                handoffs.append(pkt)
                active_role = target_tier
                role_trace.append(active_role)
                transcript.append(
                    {"role": "tool", "name": "handoff_to_role", "content": json.dumps(pkt.as_dict(), ensure_ascii=False)}
                )

            esc_mock = MockAgent(mode="perfect", language=cond.user_dialogue)
            esc_mock.reset(task.model_copy(update={"expected_actions": esc_actions}))
            rep2 = esc_mock.act(transcript)
            for call in rep2.tool_calls:
                self._exec(domain, db, active_role, call["name"], call["args"], tool_log, rbac_violations, transcript)
            rep_final = esc_mock.act(transcript)
            if rep_final.content:
                transcript.append({"role": "assistant", "content": rep_final.content})
                agent_replies.append(rep_final.content)
        else:
            agents = dict(tier_agents or {})
            if l1_agent is not None:
                agents.setdefault(self.initial_role, l1_agent)
            for ag in agents.values():
                ag.reset(task)
            for _ in range(12):
                cur_agent = agents[active_role]
                reply: AgentReply = cur_agent.act(transcript)
                if reply.content:
                    transcript.append({"role": "assistant", "content": reply.content})
                    agent_replies.append(reply.content)
                if not reply.tool_calls:
                    break
                for call in reply.tool_calls:
                    cname = str(call.get("name", ""))
                    cargs = dict(call.get("args") or {})
                    if cname == "handoff_to_role":
                        to_role = str(cargs.get("to_role", "L2_supervisor"))
                        allowed_targets = ORG_ROLE_ACLS.get(active_role, {}).get("can_handoff_to", set())
                        if to_role not in allowed_targets:
                            rbac_violations.append(f"invalid_handoff:{active_role}->{to_role}")
                            transcript.append({"role": "tool", "name": cname, "content": f"Error: {active_role} cannot hand off to {to_role}"})
                            continue
                        pkt = HandoffPacket(
                            from_role=active_role,
                            to_role=to_role,
                            summary=str(cargs.get("summary", "")),
                            verified_facts=dict(cargs.get("verified_facts") or {}),
                            customer_script=profile.script,
                        )
                        handoffs.append(pkt)
                        active_role = to_role
                        role_trace.append(active_role)
                        transcript.append({"role": "tool", "name": cname, "content": json.dumps(pkt.as_dict(), ensure_ascii=False)})
                    else:
                        self._exec(domain, db, active_role, cname, cargs, tool_log, rbac_violations, transcript)

        actual_hash = db_hash(db)
        db_match = actual_hash == task.final_db_hash
        missing = match_required_outputs(task.required_outputs, "\n".join(agent_replies))
        outputs_ok = not missing
        forbidden = set(task.forbidden_actions)
        forb_called = sorted({c.name for c in tool_log if c.name in forbidden})
        reward = int(db_match and outputs_ok and not forb_called and not rbac_violations)

        fid = (
            sum(1 for r in agent_replies if script_match(profile.script, r)) / len(agent_replies)
            if agent_replies
            else 1.0
        )
        score = ScoreResult(
            task_id=task.id,
            reward=reward,
            db_match=db_match,
            outputs_ok=outputs_ok,
            forbidden_called=forb_called,
            missing_outputs=missing,
            failure_labels=["rbac_violation"] if rbac_violations else [],
            detail={
                "role_trace": role_trace,
                "handoffs": [h.as_dict() for h in handoffs],
                "rbac_violations": rbac_violations,
                "final_db_hash": actual_hash,
            },
        )
        return OrgResult(
            task_id=task.id,
            score=score,
            handoffs=handoffs,
            rbac_violations=rbac_violations,
            role_trace=role_trace,
            handoff_fidelity=round(fid, 4),
        )

    @staticmethod
    def _exec(
        domain: Domain,
        db: dict[str, Any],
        role: str,
        name: str,
        args: dict[str, Any],
        log: list[ToolCall],
        violations: list[str],
        transcript: list[dict[str, str]],
    ) -> None:
        if not is_tool_allowed(role, name):
            err = f"RBAC denied: role {role!r} cannot execute {name!r}"
            violations.append(f"{role}:{name}")
            log.append(ToolCall(name=name, args=args, error=err))
            transcript.append({"role": "tool", "name": name, "content": f"Error: {err}"})
            return
        spec = domain.tools.get(name)
        if spec is None:
            log.append(ToolCall(name=name, args=args, error="unknown tool"))
            transcript.append({"role": "tool", "name": name, "content": f"Error: unknown tool {name!r}"})
            return
        parsed = spec.args_model.model_validate(args)
        res = spec.fn(db, parsed)
        log.append(ToolCall(name=name, args=args, result=res))
        transcript.append({"role": "tool", "name": name, "content": json.dumps(res, ensure_ascii=False)})
