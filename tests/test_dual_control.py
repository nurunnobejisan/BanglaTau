"""Tests for BanglaTau v3.5: dual control, affordance user, gov domain, dual judge."""

from __future__ import annotations

from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.judges import attribute_episode, summarize_attributions
from banglatau.oracle import replay, run_oracle
from banglatau.runner import make_agent, make_simulator, run_episode
from banglatau.schema import ExpectedAction, Task, load_tasks
from banglatau.scoring import Episode, ToolCall, score_episode

dom = load_domain("gov")


def test_tool_spec_audience_default_is_agent() -> None:
    from banglatau.domain_api import ToolSpec
    from pydantic import BaseModel

    class Args(BaseModel):
        x: int = 1

    spec = ToolSpec(
        name="t",
        description="d",
        description_bn="d",
        args_model=Args,
        fn=lambda db, args: {},
        mutating=False,
    )
    assert spec.audience == "agent"


def test_expected_action_actor_defaults_to_agent() -> None:
    action = ExpectedAction(tool="get_balance", args={})
    assert action.actor == "agent"
    client = ExpectedAction(tool="user_enter_otp", args={}, actor="user")
    assert client.actor == "user"


def test_gov_domain_loads_with_user_tools() -> None:
    user_tools = {n for n, s in dom.tools.items() if getattr(s, "audience", "agent") == "user"}
    assert {"user_enter_otp", "user_upload_document", "user_scan_qr_pay", "user_confirm_biometric_slot"} <= user_tools
    assert "approve_application" in dom.tools
    assert getattr(dom.tools["approve_application"], "audience", "agent") == "agent"


def test_gov_tasks_100_with_dual_split() -> None:
    tasks = load_tasks("gov")
    dual = [t for t in tasks if t.expected_client_actions]
    assert len(tasks) == 100
    assert len(dual) == 60
    assert all(t.domain == "gov" for t in tasks)


def test_gov_oracle_all_pass() -> None:
    results = run_oracle("gov")
    assert len(results) == 100
    assert all(r.ok for r in results)


def test_dual_control_mock_episode_passes_and_executes_client_tools() -> None:
    task = next(t for t in load_tasks("gov") if t.expected_client_actions)
    cond = get_condition("C2")
    agent = make_agent("mock/perfect", dom, cond)
    sim = make_simulator("mock/user")
    ep = run_episode(task, dom, agent, sim, cond)
    score = score_episode(task, ep)
    assert score.reward == 1
    assert score.db_match is True
    expected_clients = [a.tool for a in task.expected_client_actions]
    assert [c.name for c in ep.client_actions] == expected_clients
    assert all(c.error is None for c in ep.client_actions)
    # The agent must never execute a citizen-device tool itself.
    assert all(c.name not in expected_clients for c in ep.tool_calls)


def test_agent_cannot_call_user_audience_tools() -> None:
    task = load_tasks("gov")[0]
    cond = get_condition("C0")
    sim = make_simulator("mock/user")

    class _Agent:
        def reset(self, t: Task) -> None:
            self._t = t

        def act(self, history: list[dict[str, str]]):  # type: ignore[no-untyped-def]
            from banglatau.agent import AgentReply

            return AgentReply(
                content="I will enter the OTP for you.",
                tool_calls=[{"name": "user_enter_otp", "args": {"citizen_id": "N-1001", "code": "123456"}}],
            )

    ep = run_episode(task, dom, _Agent(), sim, cond)  # type: ignore[arg-type]
    assert any(c.error is not None for c in ep.tool_calls)
    assert all(c.name != "user_enter_otp" or c.error for c in ep.tool_calls)
    assert ep.client_actions == []


def test_affordance_user_requires_guidance() -> None:
    from banglatau.user_sim.affordance_user import AffordanceUser

    task = next(t for t in load_tasks("gov") if t.expected_client_actions)
    executed: list[str] = []

    def executor(name: str, args: dict):  # type: ignore[no-untyped-def]
        from banglatau.user_sim.affordance_user import AffordanceOutcome

        executed.append(name)
        return AffordanceOutcome(name, True, "ok")

    base = make_simulator("mock/user")
    aff = AffordanceUser(base=base, client_actions=list(task.expected_client_actions), executor=executor)
    from banglatau.realism import RealismProfile

    aff.reset(task, RealismProfile(script="bangla", address_form="apni", noise="low", seed="t"))
    # No guidance in the agent text -> nothing executes.
    assert aff.maybe_execute([{"role": "assistant", "content": "কাজ চলছে।"}]) is None
    assert executed == []
    # Guidance cue (tool name) -> executes the first pending action only.
    outcome = aff.maybe_execute([{"role": "assistant", "content": "please use user_enter_otp on your phone"}])
    assert outcome is not None and outcome.ok
    assert executed == ["user_enter_otp"]


def test_dual_judge_buckets() -> None:
    cond = get_condition("C2")
    sim = make_simulator("mock/user")
    task = next(t for t in load_tasks("gov") if t.expected_client_actions)

    # 1. Perfect episode -> no attribution.
    perfect = make_agent("mock/perfect", dom, cond)
    r1 = attribute_episode(task, run_episode(task, dom, perfect, sim, cond), condition_id="C2")
    assert r1.attribution is None

    # 2. Lazy agent: no backend work, no guidance -> backend_tool_error.
    lazy = make_agent("mock/lazy", dom, cond)
    r2 = attribute_episode(task, run_episode(task, dom, lazy, sim, cond), condition_id="C2")
    assert r2.attribution is not None and r2.attribution.value == "backend_tool_error"

    # 3. Prep done + failed final decision + no guidance -> user_guidance_communication_error.
    db = dom.fresh_db()
    calls: list[ToolCall] = []
    for action in task.expected_actions:
        if getattr(action, "actor", "agent") != "agent":
            continue
        spec = dom.tools[action.tool]
        try:
            result = spec.fn(db, spec.args_model.model_validate(action.args))
            calls.append(ToolCall(name=action.tool, args=dict(action.args), result=result))
        except Exception as exc:
            calls.append(ToolCall(name=action.tool, args=dict(action.args), error=str(exc)))
    ep3 = Episode(
        task=task,
        transcript=[{"role": "assistant", "content": "সব করে দিয়েছি।"}, {"role": "user", "content": "###DONE###"}],
        tool_calls=calls,
        final_db=db,
    )
    r3 = attribute_episode(task, ep3, condition_id="C2")
    assert r3.attribution is not None
    assert r3.attribution.value == "user_guidance_communication_error"

    # 4. Guided the citizen before unlocking the backend -> coordination_deadlock.
    db2 = dom.fresh_db()
    a0 = task.expected_actions[0]
    spec = dom.tools[a0.tool]
    result = spec.fn(db2, spec.args_model.model_validate(a0.args))
    ep4 = Episode(
        task=task,
        transcript=[
            {"role": "assistant", "content": "apnar phone e otp entry koren user_enter_otp"},
            {"role": "user", "content": "###DONE###"},
        ],
        tool_calls=[ToolCall(name=a0.tool, args=dict(a0.args), result=result)],
        final_db=db2,
    )
    r4 = attribute_episode(task, ep4, condition_id="C2")
    assert r4.attribution is not None
    assert r4.attribution.value == "coordination_deadlock"

    summary = summarize_attributions([r1, r2, r3, r4])
    assert summary["failed_episodes"] == 3
    assert summary["counts"]["backend_tool_error"] == 1
    assert summary["counts"]["user_guidance_communication_error"] == 1
    assert summary["counts"]["coordination_deadlock"] == 1


def test_gov_dual_tasks_replay_in_task_order() -> None:
    dual = [t for t in load_tasks("gov") if t.expected_client_actions]
    task = dual[10]
    order = [a.tool for a in task.expected_actions]
    actors = [getattr(a, "actor", "agent") for a in task.expected_actions]
    # Golden order interleaves agent and user actions and ends with a decision.
    assert actors.count("user") >= 1
    assert order[-1] in {"approve_application", "reject_application"}
    res = replay(task, dom)
    assert res.ok is True
