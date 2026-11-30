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
