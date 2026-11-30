from __future__ import annotations

from banglatau.agent import (
    CachedChatModel,
    MockAgent,
    NativeToolAgent,
    ReActAgent,
    ResponseCache,
    build_agent_system_prompt,
    parse_tool_calls,
)
from banglatau.domains import load_domain
from banglatau.schema import load_tasks


def test_mock_agent_perfect():
    load_domain("mfs")
    task = load_tasks("mfs")[0]
    agent = MockAgent(mode="perfect", language="english")
    agent.reset(task)
    r1 = agent.act([])
    assert r1.tool_calls
    assert len(r1.tool_calls) == len(task.expected_actions)
    r2 = agent.act([])
    assert r2.content


def test_mock_agent_lazy():
    task = load_tasks("mfs")[0]
    agent = MockAgent(mode="lazy")
    agent.reset(task)
    r = agent.act([])
    assert "cannot" in r.content.lower() or r.content


def test_parse_tool_calls_json_object():
    text = '{"tool": "get_balance", "args": {"phone": "01"}}'
    calls = parse_tool_calls(text)
    assert calls == [{"name": "get_balance", "args": {"phone": "01"}}]


def test_parse_tool_calls_array():
    text = '[{"tool":"a","args":{}},{"tool":"b","args":{"x":1}}]'
    calls = parse_tool_calls(text)
    assert len(calls) == 2


def test_parse_tool_calls_fenced():
    text = '```json\n{"tool":"x","args":{}}\n```'
    calls = parse_tool_calls(text)
    assert calls and calls[0]["name"] == "x"


def test_parse_tool_calls_none():
    assert parse_tool_calls("just text") == []


def test_build_agent_system_prompt():
    domain = load_domain("mfs")
    s = build_agent_system_prompt("mfs", domain.policy_en, domain.tools)
    assert "POLICY" in s
    assert "send_money" in s


def test_response_cache():
    cache = ResponseCache()
    msgs = [{"role": "user", "content": "hi"}]
    assert cache.get("m", msgs) is None
    assert cache.misses == 1
    cache.put("m", msgs, '{"ok":true}')
    assert cache.get("m", msgs) == '{"ok":true}'
    assert cache.hits == 1


def test_cached_chat_model():
    class FakeModel:
        model_id = "fake"

        def __init__(self):
            self.calls = 0

        def complete(self, messages, tools=None, temperature=0.0):
            self.calls += 1
            return {"content": "hi", "tool_calls": []}

    inner = FakeModel()
    cached = CachedChatModel(inner)
    r1 = cached.complete([{"role": "user", "content": "x"}])
    r2 = cached.complete([{"role": "user", "content": "x"}])
    assert r1 == r2
    assert inner.calls == 1


def test_native_tool_agent_act():
    class FakeModel:
        model_id = "fake"

        def complete(self, messages, tools=None, temperature=0.0):
            return {
                "content": "ok",
                "tool_calls": [
                    {"function": {"name": "get_balance", "arguments": '{"phone":"01"}'}}
                ],
            }

    domain = load_domain("mfs")
    agent = NativeToolAgent(model=FakeModel())
    system = build_agent_system_prompt("mfs", domain.policy_en, domain.tools)
    reply = agent.act([{"role": "user", "content": "hi"}], system, domain.tools, lang="en")
    assert reply.tool_calls and reply.tool_calls[0]["name"] == "get_balance"


def test_react_agent_act():
    class FakeModel:
        model_id = "fake"

        def complete(self, messages, tools=None, temperature=0.0):
            return {"content": '{"tool": "get_balance", "args": {"phone": "01"}}', "tool_calls": []}

    domain = load_domain("mfs")
    agent = ReActAgent(model=FakeModel())
    system = build_agent_system_prompt("mfs", domain.policy_en, domain.tools)
    reply = agent.act([{"role": "user", "content": "hi"}], system, domain.tools)
    assert reply.tool_calls and reply.tool_calls[0]["name"] == "get_balance"


def test_parse_tool_calls_invalid_json():
    calls = parse_tool_calls("{not valid json")
    assert calls == []


def test_native_tool_agent_bad_args_str():
    class FakeModel:
        model_id = "fake"

        def complete(self, messages, tools=None, temperature=0.0):
            return {
                "content": "ok",
                "tool_calls": [{"function": {"name": "get_balance", "arguments": "not-json"}}],
            }

    from banglatau.agent import build_agent_system_prompt
    from banglatau.domains import load_domain

    domain = load_domain("mfs")
    from banglatau.agent import NativeToolAgent

    agent = NativeToolAgent(model=FakeModel())
    system = build_agent_system_prompt("mfs", domain.policy_en, domain.tools)
    reply = agent.act([{"role": "user", "content": "hi"}], system, domain.tools)
    assert reply.tool_calls[0]["args"] == {}


def test_mock_agent_render_no_outputs():
    from banglatau.schema import load_tasks

    task = load_tasks("mfs")[0].model_copy(update={"required_outputs": []})
    from banglatau.agent import MockAgent

    agent = MockAgent(mode="perfect", language="bangla")
    agent.reset(task)
    agent.act([])
    r2 = agent.act([])
    assert r2.content
