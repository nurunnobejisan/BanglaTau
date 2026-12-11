from __future__ import annotations

import json

from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.runner import (
    BudgetExceeded,
    BudgetGuard,
    RunConfig,
    budget_limit_from_env,
    make_agent,
    make_simulator,
    resolve_budget_limit,
    run_episode,
    run_experiment,
)
from banglatau.schema import load_tasks
from banglatau.tasksets import load_manifest


def test_budget_guard():
    b = BudgetGuard(limit_usd=1.0)
    b.charge(0.5)
    assert b.spent_usd == 0.5
    import pytest

    with pytest.raises(BudgetExceeded):
        b.charge(10.0)


def test_budget_from_env(monkeypatch):
    monkeypatch.setenv("BANGLATAU_BUDGET_USD", "2.5")
    b = BudgetGuard.from_env()
    assert b.limit_usd == 2.5
    b2 = BudgetGuard.from_env(default=7.0)
    # env set, so uses env
    assert b2.limit_usd == 2.5


def test_budget_limit_from_env(monkeypatch):
    monkeypatch.delenv("BANGLATAU_BUDGET_USD", raising=False)
    assert budget_limit_from_env() is None
    monkeypatch.setenv("BANGLATAU_BUDGET_USD", "0")
    assert budget_limit_from_env() == 0.0


def test_resolve_budget_limit_precedence(monkeypatch):
    monkeypatch.delenv("BANGLATAU_BUDGET_USD", raising=False)
    assert resolve_budget_limit(None) == 50.0
    monkeypatch.setenv("BANGLATAU_BUDGET_USD", "0")
    assert resolve_budget_limit(None) == 0.0
    # An explicit flag/config value wins over the environment.
    assert resolve_budget_limit(10.0) == 10.0
    assert RunConfig(domain="mfs").budget_usd is None


def test_run_episode_mock():
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    cond = get_condition("C2")
    agent = make_agent("mock/perfect", domain, cond)
    sim = make_simulator("mock/user")
    ep = run_episode(task, domain, agent, sim, cond, max_steps=5)
    assert ep.final_db is not None
    assert isinstance(ep.transcript, list)


def test_run_experiment_mock(tmp_path):
    config = RunConfig(
        domain="mfs", condition="C2", agent="mock/perfect", user="mock/user", trials=1, dry_run=True
    )
    out = tmp_path / "result.json"
    result = run_experiment(config, out=out)
    assert out.exists()
    assert result["aggregate"]["n_tasks"] == load_manifest("v1.0")["per_domain_counts"]["mfs"]
    assert result["cost_usd"] == 0.0
    assert result["dry_run"] is True


def test_mock_run_is_always_marked_dry_run(tmp_path):
    from banglatau.leaderboard import collect_results

    config = RunConfig(
        domain="mfs",
        condition="C2",
        agent="mock/perfect",
        user="mock/user",
        trials=1,
        dry_run=False,
    )
    out = tmp_path / "mock_result.json"
    result = run_experiment(config, out=out)
    assert result["dry_run"] is True
    assert json.loads(out.read_text(encoding="utf-8"))["dry_run"] is True
    assert collect_results(tmp_path) == []


def test_make_agent_lazy():
    domain = load_domain("mfs")
    cond = get_condition("C0")
    a = make_agent("mock/lazy", domain, cond)
    assert a is not None


def test_make_simulator_mock():
    s = make_simulator("mock/user")
    assert s is not None


def test_run_config_condition_obj():
    c = RunConfig(domain="mfs").condition_obj()
    assert c.id == "C2"


def test_llm_agent_adapter_native():
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import LLMAgentAdapter
    from banglatau.schema import load_tasks

    domain = load_domain("mfs")
    cond = get_condition("C3")

    class FakeModel:
        model_id = "fake"

        def complete(self, messages, tools=None, temperature=0.0):
            return {"content": "ok", "tool_calls": []}

    adapter = LLMAgentAdapter(model=FakeModel(), strategy="native", condition=cond, domain=domain)
    task = load_tasks("mfs")[0]
    adapter.reset(task)
    r = adapter.act([{"role": "user", "content": "hi"}])
    assert r.content == "ok"


def test_llm_agent_adapter_react():
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import LLMAgentAdapter
    from banglatau.schema import load_tasks

    domain = load_domain("mfs")
    cond = get_condition("C0")

    class FakeModel:
        model_id = "fake"

        def complete(self, messages, tools=None, temperature=0.0):
            return {
                "content": '{"tool": "get_balance", "args": {"phone": "01000000101"}}',
                "tool_calls": [],
            }

    adapter = LLMAgentAdapter(model=FakeModel(), strategy="react", condition=cond, domain=domain)
    task = load_tasks("mfs")[0]
    adapter.reset(task)
    r = adapter.act([{"role": "user", "content": "hi"}])
    assert r.tool_calls


def test_execute_unknown_tool_and_error():
    from banglatau.domains import load_domain
    from banglatau.runner import _execute

    domain = load_domain("mfs")
    db = domain.fresh_db()
    log = []
    obs = _execute(domain, db, {"name": "nope_tool", "args": {}}, log)
    assert "unknown tool" in obs
    assert log[-1].error == "unknown tool"
    obs2 = _execute(domain, db, {"name": "get_transaction", "args": {"txn_id": "NOPE"}}, log)
    assert obs2.startswith("Error:")
    obs3 = _execute(domain, db, {"name": "get_balance", "args": {"phone": 123}}, log)
    assert obs3.startswith("Error:")


def test_run_episode_done_token_first():
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import make_agent, run_episode
    from banglatau.schema import load_tasks

    domain = load_domain("mfs")

    class DoneSim:
        def reset(self, task, profile):
            pass

        def respond(self, history):
            return "###DONE###"

    task = load_tasks("mfs")[0]
    cond = get_condition("C2")
    agent = make_agent("mock/perfect", domain, cond)
    ep = run_episode(task, domain, agent, DoneSim(), cond, max_steps=3)
    assert ep.transcript and "###DONE###" in ep.transcript[0]["content"]


def test_make_agent_react_spec():
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import make_agent

    domain = load_domain("mfs")
    cond = get_condition("C0")
    a = make_agent("react:openai/gpt-4o", domain, cond)
    assert a is not None


def test_make_simulator_llm_spec():
    from banglatau.runner import make_simulator

    s = make_simulator("openai/gpt-4o")
    assert s is not None


def test_run_trials():
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import make_agent, make_simulator, run_trials
    from banglatau.schema import load_tasks

    domain = load_domain("mfs")
    cond = get_condition("C2")
    agent = make_agent("mock/perfect", domain, cond)
    sim = make_simulator("mock/user")
    task = load_tasks("mfs")[0]
    scores, replies = run_trials(task, domain, agent, sim, cond, trials=2, max_steps=5)
    assert len(scores) == 2
    assert isinstance(replies, list)
