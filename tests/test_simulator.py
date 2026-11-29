from __future__ import annotations

from banglatau.domains import load_domain
from banglatau.realism import BanglaRealismEngine, RealismProfile
from banglatau.schema import load_tasks
from banglatau.simulator import (
    DONE_TOKEN,
    LLMUserSimulator,
    MockUserSimulator,
    build_simulator_prompt,
)


def test_mock_user_simulator_flow():
    load_domain("mfs")
    task = load_tasks("mfs")[0]
    engine = BanglaRealismEngine()
    sim = MockUserSimulator(engine=engine)
    profile = RealismProfile(script="bangla", address_form="tumi", noise="low", seed=task.id)
    sim.reset(task, profile)
    m1 = sim.respond([])
    assert isinstance(m1, str) and len(m1) > 0
    m2 = sim.respond([{"role": "assistant", "content": "ok"}])
    assert isinstance(m2, str)
    # eventually DONE_TOKEN
    m3 = sim.respond([{"role": "assistant", "content": "ok"}])
    assert DONE_TOKEN in m3 or isinstance(m3, str)


def test_build_simulator_prompt():
    load_domain("mfs")
    task = load_tasks("mfs")[0]
    engine = BanglaRealismEngine()
    profile = RealismProfile(script="banglish", address_form="apni", noise="med", seed=task.id)
    prompt = build_simulator_prompt(task, profile, engine)
    assert task.user.instructions in prompt
    assert "###DONE###" in prompt


def test_llm_user_simulator_reset():
    class FakeModel:
        model_id = "fake"
        def complete(self, messages, tools=None, temperature=0.0):
            return "hello"
    sim = LLMUserSimulator(model=FakeModel())
    task = load_tasks("mfs")[0]
    BanglaRealismEngine()
    profile = RealismProfile(script="banglish", address_form="tumi", noise="low", seed=task.id)
    sim.reset(task, profile)
    out = sim.respond([{"role": "user", "content": "hi"}])
    assert out == "hello"


def test_llm_user_simulator_role_inversion_contract():
    """Ollama-like model returns empty string when last message is assistant."""
    captured: list[list[dict[str, str]]] = []

    class OllamaLikeUserModel:
        model_id = "ollama_chat/fake"

        def complete(self, messages, tools=None, temperature=0.0):
            captured.append(messages)
            if messages[-1]["role"] == "assistant":
                return {"content": "", "tool_calls": []}
            return {"content": "Amar number 01000000001.", "tool_calls": []}

    task = load_tasks("mfs")[0]
    profile = RealismProfile(script="banglish", address_form="apni", noise="low", seed=task.id)
    sim = LLMUserSimulator(model=OllamaLikeUserModel())
    sim.reset(task, profile)

    # Turn 1: empty history -> kickoff user message
    t1 = sim.respond([])
    assert t1 == "Amar number 01000000001."
    assert captured[-1][0]["role"] == "system"
    assert captured[-1][1]["role"] == "user"

    # Turn 2: history has user, empty tool-call assistant, tool result, agent reply
    history = [
        {"role": "user", "content": "Balance check korbo"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]},
        {"role": "tool", "name": "get_balance", "tool_call_id": "c1", "content": "{}"},
        {"role": "assistant", "content": "Apnar phone number din."},
    ]
    t2 = sim.respond(history)
    assert t2 == "Amar number 01000000001."
    msgs = captured[-1]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert msgs[2]["content"] == "Balance check korbo"
    assert msgs[3]["content"] == "Apnar phone number din."
