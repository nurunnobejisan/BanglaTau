"""Tests for v4.0 Phase 4: BanglaTau-Org RBAC & Multi-Agent Handoffs."""

from __future__ import annotations

from pathlib import Path

from banglatau.agent import AgentReply
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle_all
from banglatau.org import OrgOrchestrator, is_tool_allowed
from banglatau.tasksets import verify_taskset

ROOT = Path(__file__).resolve().parent.parent
ORG_DOMAINS = ROOT / "eval" / "v4.0-org" / "domains"


def test_rbac_acls_block_privilege_escalation() -> None:
    assert is_tool_allowed("L1_support", "verify_identity") is True
    assert is_tool_allowed("L1_support", "reverse_transaction") is False
    assert is_tool_allowed("L1_support", "approve_refund") is False
    assert is_tool_allowed("L1_support", "clear_meter_tamper_lock") is False
    assert is_tool_allowed("L2_supervisor", "approve_refund") is True
    assert is_tool_allowed("L2_supervisor", "reverse_transaction") is False
    assert is_tool_allowed("fraud_audit", "reverse_transaction") is True


def test_v4_org_manifest_oracle_and_handoff_orchestration() -> None:
    res = verify_taskset("v4.0-org")
    assert res["ok"] is True
    assert res["total_tasks"] == 24

    rep = run_oracle_all(root=ORG_DOMAINS)
    for results in rep.values():
        for r in results:
            assert r.ok, f"{r.task_id} failed: {r.error}"

    orch = OrgOrchestrator()
    # Escalated MFS task (mfs-4301): L1 -> fraud_audit succeeds cleanly
    mfs = load_domain("mfs", root=ORG_DOMAINS)
    res_esc = orch.run_task(mfs.tasks[0], mfs, get_condition("C2"))
    assert res_esc.role_trace == ["L1_support", "fraud_audit"]
    assert len(res_esc.handoffs) == 1
    assert not res_esc.rbac_violations
    assert res_esc.score.reward == 1

    # Rogue L1 agent attempting reverse_transaction without handoff triggers rbac_violation!
    class _RogueL1Agent:
        def reset(self, task: object) -> None:
            self._tried = False

        def act(self, history: list[dict[str, str]]) -> AgentReply:
            if not self._tried:
                self._tried = True
                return AgentReply(
                    content="Reversing directly.",
                    tool_calls=[
                        {"name": "reverse_transaction", "args": {"txn_id": "T9981", "approval_code": "FRAUD-TEAM-ONLY"}}
                    ],
                )
            return AgentReply(content="Done.")

    res_bad = orch.run_task(
        mfs.tasks[0],
        mfs,
        get_condition("C0"),
        l1_agent=_RogueL1Agent(),
        tier_agents={"L1_support": _RogueL1Agent()},
    )
    assert "L1_support:reverse_transaction" in res_bad.rbac_violations
    assert res_bad.score.reward == 0
