"""Phase 6a tests: fertility measurement and train-only zero-shot commands."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import tokenizer_fertility as tf  # noqa: E402


class _StubEncoding:
    def __init__(self, ids: list[int]) -> None:
        self.ids = ids


class _StubTokenizer:
    @classmethod
    def from_file(cls, path: str) -> _StubTokenizer:
        return cls()

    def encode(self, text: str, add_special_tokens: bool = False) -> _StubEncoding:
        assert add_special_tokens is False
        return _StubEncoding([1] * len(text.split()))


def test_measure_uses_word_tokens() -> None:
    result = tf.measure(Path("unused.json"), ["one two three", "four five"], _StubTokenizer)
    assert result == {"tokens": 5, "words": 5, "tokens_per_word": 1.0}


def test_zero_shot_commands_point_at_train_dev_subset() -> None:
    config = tf._load_yaml(tf.DEFAULT_CONFIG)
    commands = tf.zero_shot_commands(config, ROOT / "train" / "reports")
    assert len(commands) == 4
    for command in commands:
        assert "BANGLATAU_DOMAINS=$PWD/train/domains" in command
        assert "--limit 20" in command
        assert "hosted_vllm/fixed-simulator" in command
        assert "--agent hosted_vllm/" in command
        assert "domains/mfs/tasks.jsonl" not in command


def test_committed_fertility_report_has_real_counts() -> None:
    report = json.loads(
        (ROOT / "train" / "reports" / "tokenizer_fertility.json").read_text(encoding="utf-8")
    )
    assert report["zero_shot"]["status"] == "not_measured"
    assert len(report["fertility"]) == 4
    for row in report["fertility"]:
        assert row["status"] == "measured"
        for script in ("bangla", "banglish", "mixed"):
            assert row[script]["words"] > 1000
            assert 0 < row[script]["tokens_per_word"] < 10
