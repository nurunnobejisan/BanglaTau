"""Phase 6b/6c tests: assistant masking, mix, curriculum, dry-run entrypoints."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import dpo  # noqa: E402
import grpo  # noqa: E402
import sft  # noqa: E402
import sft_logic as sl  # noqa: E402


class _CharTokenizer:
    """One token per character; makes mask assertions exact."""

    def apply_chat_template(
        self, messages, *, tools=None, tokenize=True, add_generation_prompt=False
    ):
        assert tokenize is True and not add_generation_prompt
        parts = []
        for message in messages:
            text = str(message.get("content") or "")
            for call in message.get("tool_calls") or []:
                text += f"[tool:{call['name']}:{call.get('args', {})}]"
            parts.append(f"<{message['role']}>{text}</{message['role']}>")
        return [ord(ch) for ch in "".join(parts)]


def test_assistant_mask_labels_only_assistant_turns() -> None:
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "ask"},
        {
            "role": "assistant",
            "content": "check",
            "tool_calls": [{"name": "get_balance", "args": {}}],
        },
        {"role": "tool", "name": "get_balance", "content": "result"},
        {"role": "assistant", "content": "done"},
    ]
    labels = sl.assistant_token_mask(_CharTokenizer(), messages, [])
    assert len(labels) > 0
    assert set(labels) == {0, 1}
    # The first assistant span begins after the system+user prefix.
    prefix = len("<system>sys</system>") + len("<user>ask</user>")
    assert labels[prefix] == 1
    # Tool-call tokens live inside the assistant message, so they are labelled 1.
    assert labels[prefix + len("<assistant>check")] == 1
    assert 0 in labels and 1 in labels


def test_mix_records_shortfalls_without_fabricating() -> None:
    gold = [{"task_id": f"mfs-{i}", "cmi": {"cmi": float(i)}} for i in range(10)]
    rows, record = sl.build_mix(
        gold,
        general_bangla=[{"x": 1}],
        weights={
            "banglatau": 0.75,
            "general_bangla": 0.15,
            "general_tools": 0.10,
        },
    )
    assert record["counts"]["banglatau"] == 8
    assert record["counts"]["general_bangla"] == 1
    assert record["counts"]["general_tools"] == 0
    assert record["counts"]["general_tools_shortfall"] == 1
    assert all("source" in row for row in rows)


def test_cmi_curriculum_and_batches() -> None:
    rows = [
        {"task_id": "c", "cmi": {"cmi": 50}},
        {"task_id": "a", "cmi": {"cmi": 0}},
        {"task_id": "b", "cmi": {"cmi": 20}},
    ]
    ordered = sl.order_by_cmi(rows, ascending=True)
    assert [r["task_id"] for r in ordered] == ["a", "b", "c"]
    assert len(sl.make_batches(ordered, 2)) == 2
    with pytest.raises(ValueError):
        sl.make_batches(ordered, 0)


def test_sft_dpo_dry_run_writes_cards(tmp_path: Path) -> None:
    sft_cfg = sft._load_yaml(sft.DEFAULT_CONFIG)
    assert sft_cfg["base_model"] == "Qwen/Qwen2.5-7B-Instruct"
    assert sft.main(["--dry-run", "--model-card-dir", str(tmp_path / "sft")]) == 0
    card = json.loads((tmp_path / "sft" / "model_card.json").read_text(encoding="utf-8"))
    assert card["stage"] == "sft" and card["data"]["status"] == "dry_run"
    assert card["data"]["mix"]["counts"]["banglatau"] > 0

    assert dpo.main(["--dry-run", "--model-card-dir", str(tmp_path / "dpo")]) == 0
    dcard = json.loads((tmp_path / "dpo" / "model_card.json").read_text(encoding="utf-8"))
    assert dcard["data"]["pairs"] == 10240
    assert len(dcard["data"]["pair_types"]) == 10


def test_grpo_dry_run_uses_train_tasks_only(tmp_path: Path) -> None:
    assert grpo.main(["--dry-run", "--model-card-dir", str(tmp_path / "grpo")]) == 0
    card = json.loads((tmp_path / "grpo" / "model_card.json").read_text(encoding="utf-8"))
    summary = card["data"]["cpu_rollout"]
    assert summary["episodes"] == 140
    assert summary["successful"] == 140
    assert set(summary["by_condition"]) == {"C0", "C1", "C2", "C3"}
