"""Phase 3 tests: SFT export, language fidelity and chat-template round-trip."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import chat_template as ct  # noqa: E402
import export_sft as es  # noqa: E402
from banglatau.realism.engine import address_form_of  # noqa: E402
from banglatau.scoring import match_required_outputs  # noqa: E402

SFT = ROOT / "train" / "sft"
CONDITIONS = {"C0", "C1", "C2", "C3"}
DOMAINS = ("mfs", "fcommerce", "bank", "telecom", "utility_bill", "rideshare", "eticket")


def _samples(domain: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in (SFT / f"{domain}.jsonl").read_text().splitlines()]


def test_chat_template_round_trip() -> None:
    calls = [
        {"name": "get_balance", "args": {"phone": "01000000901"}},
        {"name": "send_money", "args": {"amount": 500, "to_phone": "01000000902"}},
    ]
    messages = [
        {"role": "system", "content": "policy"},
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "", "tool_calls": ct.to_openai_calls(calls)},
    ]
    tools = [{"type": "function", "function": {"name": "get_balance"}}]
    rendered = ct.apply_native_template(ct.StubTokenizer(), messages, tools)
    assert "<|assistant|>" in rendered
    assert ct.parse_native_tool_calls(rendered) == calls


def test_openai_helpers_filter_and_convert() -> None:
    assert ct.to_openai_tools([{"type": "function"}, {"type": "text"}]) == [{"type": "function"}]
    converted = ct.to_openai_calls([{"name": "x", "args": {"a": 1}}])
    assert converted[0]["type"] == "function"
    assert json.loads(converted[0]["function"]["arguments"]) == {"a": 1}


def test_export_is_deterministic() -> None:
    domain = es.load_domain("mfs", root=es.DOMAINS)
    task = domain.tasks[0]
    condition = next(c for c in es.list_conditions() if c.id == "C2")
    first = es.export_task(task, domain, condition, 0)
    second = es.export_task(task, domain, condition, 0)
    assert first == second


def test_all_samples_tagged_and_structured() -> None:
    stats = json.loads((SFT / "stats.json").read_text(encoding="utf-8"))
    assert stats["total"] == 10240
    assert stats["conditions"] == dict.fromkeys(CONDITIONS, 2560)
    assert stats["domains"]["mfs"] == 2080
    assert stats["domains"]["eticket"] == 640
    seen: set[tuple[str, str]] = set()
    for domain in DOMAINS:
        rows = _samples(domain)
        assert len(rows) == stats["domains"][domain]
        for row in rows:
            assert row["condition"] in CONDITIONS
            assert 0.0 <= row["cmi"]["cmi"] <= 50.0
            assert isinstance(row["cmi"]["tagger_version"], str)
            assert row["messages"][0]["role"] == "user"
            assert row["messages"][-1]["role"] == "assistant"
            assert row["tool_names"] and row["system"]
            seen.add((str(row["task_id"]), str(row["condition"])))
    assert len(seen) == 10240


def test_assistant_never_uses_tui_and_replies_state_outputs() -> None:
    checked = 0
    for domain in DOMAINS:
        for row in _samples(domain):
            assistant = [
                str(m.get("content") or "") for m in row["messages"] if m["role"] == "assistant"
            ]
            assert all(address_form_of(text) != "tui" for text in assistant)
            if row["trap"]:
                continue
            assert match_required_outputs(list(row["required_outputs"]), assistant[-1]) == [], (
                row["task_id"],
                row["condition"],
                assistant[-1],
            )
            checked += 1
    assert checked > 6000


def test_tool_calls_match_gold_actions() -> None:
    for domain in DOMAINS:
        for row in _samples(domain)[:80]:
            calls = [
                c
                for m in row["messages"]
                if m["role"] == "assistant" and m.get("tool_calls")
                for c in m["tool_calls"]
            ]
            gold = row["gold_actions"]
            assert [c["name"] for c in calls] == [a["name"] for a in gold]
            tool_msgs = [m for m in row["messages"] if m["role"] == "tool"]
            assert len(tool_msgs) == len(calls)


def test_c3_uses_bengali_policy_and_tools() -> None:
    rows = _samples("mfs")
    c3 = next(r for r in rows if r["condition"] == "C3")
    c0 = next(r for r in rows if r["condition"] == "C0")
    assert c3["tools_lang"] == "bn" and c0["tools_lang"] == "en"
    assert c3["system"] != c0["system"]
    assert any("\u0980" <= ch <= "\u09ff" for ch in c3["system"])
