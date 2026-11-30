from __future__ import annotations

import json

from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.runner import (
    BudgetExceeded,
    BudgetGuard,
    RunConfig,
    make_agent,
    make_simulator,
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
    config = RunConfig(domain="mfs", condition="C2", agent="mock/perfect", user="mock/user", trials=1, dry_run=True)
    out = tmp_path / "result.json"
    result = run_experiment(config, out=out)
    assert out.exists()
    assert result["aggregate"]["n_tasks"] == load_manifest("v2.0")["per_domain_counts"]["mfs"]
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
            return {"content": '{"tool": "get_balance", "args": {"phone": "01000000101"}}', "tool_calls": []}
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
        def reset(self, task, profile): pass
        def respond(self, history): return "###DONE###"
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


def test_openai_tool_call_transcript_contract():
    """OpenAI-compatible models require assistant.tool_calls with ids before tool messages."""
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import LLMAgentAdapter, run_episode
    from banglatau.schema import load_tasks

    class StrictOpenAIModel:
        model_id = "openai/strict-fake"

        def __init__(self) -> None:
            self.calls = 0

        def complete(self, messages, tools=None, temperature=0.0):
            # Validate OpenAI tool-call ordering & tool_call_id rules
            pending_ids: list[str] = []
            for msg in messages:
                role = msg.get("role")
                if role == "assistant" and msg.get("tool_calls"):
                    for tc in msg["tool_calls"]:
                        tc_id = tc.get("id")
                        if not tc_id:
                            raise ValueError("assistant tool_call missing id")
                        pending_ids.append(tc_id)
                elif role == "tool":
                    tc_id = msg.get("tool_call_id")
                    if not tc_id or tc_id not in pending_ids:
                        raise ValueError(f"orphan tool message tool_call_id={tc_id!r}")
                    pending_ids.remove(tc_id)
                elif pending_ids:
                    raise ValueError(f"unanswered tool_calls: {pending_ids}")
            if pending_ids:
                raise ValueError(f"unanswered tool_calls at end: {pending_ids}")

            self.calls += 1
            if self.calls == 1:
                # Simulate Ollama omitting call id
                return {
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "get_account",
                                "arguments": '{"phone": "01000000001"}',
                            }
                        }
                    ],
                }
            return {"content": "Checked your account.", "tool_calls": []}

    class TwoTurnSim:
        def __init__(self) -> None:
            self.turns = 0

        def reset(self, task, profile):
            self.turns = 0

        def respond(self, history):
            self.turns += 1
            return "Check account 01000000001" if self.turns == 1 else "###DONE###"

    domain = load_domain("mfs")
    cond = get_condition("C0")
    task = load_tasks("mfs")[0]
    agent = LLMAgentAdapter(model=StrictOpenAIModel(), strategy="native", condition=cond, domain=domain)
    ep = run_episode(task, domain, agent, TwoTurnSim(), cond, max_steps=5)
    assert not ep.hit_step_limit
    tool_msgs = [m for m in ep.transcript if m.get("role") == "tool"]
    assert len(tool_msgs) == 1 and tool_msgs[0].get("tool_call_id")
    asst_tool_msgs = [m for m in ep.transcript if m.get("role") == "assistant" and m.get("tool_calls")]
    assert len(asst_tool_msgs) == 1
    assert asst_tool_msgs[0]["tool_calls"][0]["id"] == tool_msgs[0]["tool_call_id"]


def test_empty_reasoning_content_marks_infra_error():
    """Empty content with non-empty reasoning must set infra_error=True."""
    from banglatau.agent import EmptyReasoningContentError
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import LLMAgentAdapter, run_episode
    from banglatau.schema import load_tasks

    class ReasoningOnlyModel:
        model_id = "ollama_chat/fake"

        def complete(self, messages, tools=None, temperature=0.0):
            raise EmptyReasoningContentError("empty content with reasoning")

    class OneTurnSim:
        def reset(self, task, profile):
            pass

        def respond(self, history):
            return "amar balance dekho"

    domain = load_domain("mfs")
    cond = get_condition("C2")
    task = load_tasks("mfs")[0]
    agent = LLMAgentAdapter(model=ReasoningOnlyModel(), strategy="native", condition=cond, domain=domain)
    ep = run_episode(task, domain, agent, OneTurnSim(), cond, max_steps=5)
    assert ep.infra_error is True


def test_simulator_empty_fails_fast():
    """Three consecutive empty user turns must abort early with simulator_empty."""
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import make_agent, run_episode
    from banglatau.schema import load_tasks
    from banglatau.scoring import score_episode

    class EmptySim:
        def __init__(self) -> None:
            self.calls = 0

        def reset(self, task, profile):
            self.calls = 0

        def respond(self, history):
            self.calls += 1
            return ""

    domain = load_domain("mfs")
    cond = get_condition("C2")
    task = load_tasks("mfs")[0]
    agent = make_agent("mock/perfect", domain, cond)
    sim = EmptySim()
    ep = run_episode(task, domain, agent, sim, cond, max_steps=30)
    assert ep.infra_error is True
    assert ep.simulator_empty is True
    assert sim.calls == 3
    scored = score_episode(task, ep)
    assert "infra_error" in scored.failure_labels
    assert "simulator_empty" in scored.failure_labels


def test_save_transcripts_default_on_limit_and_cli_doctor(tmp_path):
    """--limit defaults to saving transcripts JSONL; doctor exits 0 on valid mock."""
    import json

    from banglatau.cli import main

    out_json = tmp_path / "run.json"
    rc = main([
        "run",
        "--domain", "mfs",
        "--condition", "C2",
        "--agent", "mock/perfect",
        "--user", "mock/user",
        "--limit", "2",
        "--budget", "0",
        "--out", str(out_json),
    ])
    assert rc == 0
    t_path = out_json.with_suffix(".transcripts.jsonl")
    assert t_path.exists()
    rows = [json.loads(line) for line in t_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 2
    assert all("transcript" in r and "tool_log" in r for r in rows)

    rc_doc = main(["doctor", "--agent", "mock/perfect", "--user", "mock/user", "--domain", "mfs", "--condition", "C2"])
    assert rc_doc == 0


def test_budget_guard_thread_safety():
    import threading

    b = BudgetGuard(limit_usd=10.0)
    threads = [threading.Thread(target=b.charge, args=(0.001,)) for _ in range(100)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert abs(b.spent_usd - 0.1) < 1e-9


def test_run_experiment_workers_concurrent_mock(tmp_path):
    """workers > 1 must produce the same task coverage as the sequential path."""
    config = RunConfig(
        domain="mfs",
        condition="C2",
        agent="mock/perfect",
        user="mock/user",
        trials=2,
        dry_run=True,
        workers=3,
    )
    out = tmp_path / "concurrent.json"
    result = run_experiment(config, out=out)
    assert result["workers"] == 3
    assert result["aggregate"]["n_tasks"] == load_manifest("v2.0")["per_domain_counts"]["mfs"]
    # every task scored with the full trial count
    assert all(len(v) == 2 for v in result["tasks"].values())
    assert result["aggregate"]["mean_reward"] == 1.0


def test_run_experiment_workers_matches_sequential(tmp_path):
    seq = run_experiment(
        RunConfig(domain="bank", condition="C1", agent="mock/perfect", user="mock/user",
                  trials=1, dry_run=True, limit=4, seed=7),
    )
    conc = run_experiment(
        RunConfig(domain="bank", condition="C1", agent="mock/perfect", user="mock/user",
                  trials=1, dry_run=True, limit=4, seed=7, workers=2),
    )
    assert seq["tasks"].keys() == conc["tasks"].keys()
    assert seq["aggregate"]["mean_reward"] == conc["aggregate"]["mean_reward"]
    assert seq["aggregate"]["pass_hat"] == conc["aggregate"]["pass_hat"]


def test_run_experiment_records_duration(tmp_path):
    result = run_experiment(
        RunConfig(domain="mfs", condition="C2", agent="mock/perfect", user="mock/user",
                  trials=1, dry_run=True, limit=3),
    )
    assert result["aggregate"]["mean_episode_s"] >= 0.0
    assert result["duration_s"] >= 0.0
    for trial in result["tasks"].values():
        assert isinstance(trial[0]["detail"]["duration_s"], float)


def test_transcripts_sorted_and_have_duration(tmp_path):
    config = RunConfig(
        domain="mfs", condition="C2", agent="mock/perfect", user="mock/user",
        trials=1, dry_run=True, limit=3, save_transcripts=True,
    )
    out = tmp_path / "r.json"
    run_experiment(config, out=out)
    lines = [json.loads(row) for row in (tmp_path / "r.transcripts.jsonl").read_text(encoding="utf-8").splitlines()]
    ids = [row["task_id"] for row in lines]
    assert ids == sorted(ids)
    assert all("duration_s" in row for row in lines)
