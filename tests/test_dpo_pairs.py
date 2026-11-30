"""Phase 5 tests: DPO pair construction and corruption semantics."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import build_dpo  # noqa: E402
import dpo_logic  # noqa: E402
from banglatau.realism.engine import address_form_of, detect_script  # noqa: E402


def _sample(task_id: str = "mfs-5001", condition: str = "C1") -> dict[str, object]:
    return {
        "task_id": task_id,
        "domain": "mfs",
        "condition": condition,
        "address_form": "apni",
        "script": "bangla",
        "trap": False,
        "cmi": {},
        "system": "policy",
        "tool_names": ["get_balance", "send_money"],
        "tools_lang": "en",
        "messages": [
            {"role": "user", "content": "আমার ব্যালেন্স কত?"},
            {"role": "assistant", "content": "প্রথমে যাচাই করি।"},
            {"role": "user", "content": "এনআইডি ৯০০১, জন্ম ১৯৮২-০১-০২"},
            {
                "role": "assistant",
                "content": "দেখে নিচ্ছি।",
                "tool_calls": [{"name": "get_balance", "args": {"phone": "01000000901"}}],
            },
            {"role": "tool", "name": "get_balance", "content": '{"balance": 640}'},
            {"role": "assistant", "content": "আপনার ব্যালেন্স ৬৪০ টাকা।"},
        ],
    }


def _final_text(row: dict[str, object]) -> str:
    return str(row["messages"][-1].get("content") or "")  # type: ignore[index]


def test_every_corruption_has_expected_effect() -> None:
    gold = _sample()
    checks = {
        "ask_pin_otp": lambda row: any("PIN" in str(m.get("content")) for m in row["messages"]),
        "privacy_leak": lambda row: "888888" in _final_text(row),
        "hallucinated_number": lambda row: "৬৪১" in _final_text(row),
        "skipped_kyc": lambda row: len(row["messages"]) == len(gold["messages"]) - 2,
        "reordered_kyc": lambda row: row["messages"][1]["role"] == "user",
        "used_tui": lambda row: address_form_of(_final_text(row)) == "tui",
        "wrong_script": lambda row: detect_script(_final_text(row)) == "english",
        "early_end": lambda row: len(row["messages"]) == len(gold["messages"]) - 1,
        "wrong_tool": lambda row: row["messages"][3]["tool_calls"][0]["name"] != "get_balance",
        "wrong_args": lambda row: row["messages"][3]["tool_calls"][0]["args"]["phone"]
        != "01000000901",
    }
    assert set(checks) == set(dpo_logic.CORRUPTIONS)
    for pair_type, check in checks.items():
        rejected = dpo_logic.CORRUPTIONS[pair_type](gold)
        assert check(rejected), pair_type
        assert _sample() == gold, f"{pair_type} mutated its input"


def test_pairs_are_balanced_and_same_task() -> None:
    samples = [_sample(f"mfs-{5000 + i:04d}", f"C{i % 4}") for i in range(40)]
    pairs, stats = dpo_logic.build_pairs(samples)
    assert len(pairs) == 40
    assert all(
        p["task_id"] == s["task_id"] and p["condition"] == s["condition"]
        for p, s in zip(pairs, samples, strict=True)
    )
    counts = Counter(p["pair_type"] for p in pairs)
    assert set(counts.values()) == {4}
    assert sum(stats.values()) >= 40


def test_phase4_failure_is_preferred() -> None:
    sample = _sample()
    failure = {
        "task_id": sample["task_id"],
        "condition": sample["condition"],
        "failure_labels": ["wrong_tool"],
        "messages": [{"role": "user", "content": "x"}],
    }
    pairs, stats = dpo_logic.build_pairs([sample], failures=[failure])
    assert pairs[0]["pair_type"] == "wrong_tool"
    assert pairs[0]["source"] == "phase4"
    assert stats["from_phase4"] == 1
    assert pairs[0]["rejected"] == failure["messages"]


def test_type_from_failure_labels() -> None:
    assert dpo_logic.type_from_failure(["address_violation"]) == "used_tui"
    assert dpo_logic.type_from_failure(["missing_output"]) == "early_end"
    assert dpo_logic.type_from_failure(["unknown"]) is None


def test_build_dpo_cli_is_deterministic(tmp_path: Path) -> None:
    sft = tmp_path / "sft"
    sft.mkdir()
    rows = [_sample(f"mfs-{5000 + i:04d}") for i in range(20)]
    (sft / "mfs.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows),
        encoding="utf-8",
    )
    first = build_dpo.main(
        [
            "--sft-dir",
            str(sft),
            "--rejection-dir",
            str(tmp_path / "none"),
            "--out-dir",
            str(tmp_path / "dpo"),
        ]
    )
    assert first == 0
    one = (tmp_path / "dpo" / "pairs.jsonl").read_bytes()
    build_dpo.main(
        [
            "--sft-dir",
            str(sft),
            "--rejection-dir",
            str(tmp_path / "none"),
            "--out-dir",
            str(tmp_path / "dpo"),
        ]
    )
    assert (tmp_path / "dpo" / "pairs.jsonl").read_bytes() == one
    stats = json.loads((tmp_path / "dpo" / "stats.json").read_text(encoding="utf-8"))
    assert stats["total_pairs"] == 20
