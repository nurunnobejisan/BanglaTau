"""Slow GPU smoke tests — skipped by CI; run manually on a GPU host.

They verify that the lazy heavy imports resolve and configs load. They do not
download weights or train, so they never make network/GPU calls in CI.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
if str(SCRIPTS_TRAIN) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_TRAIN))


@pytest.mark.slow
def test_transformers_peft_available() -> None:
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    pytest.importorskip("peft")
    import sft

    config = sft._load_yaml(sft.DEFAULT_CONFIG)
    assert config["base_model"] == "Qwen/Qwen2.5-7B-Instruct"


@pytest.mark.slow
def test_trl_available() -> None:
    pytest.importorskip("trl")
    import dpo
    import grpo

    assert dpo._load_yaml(dpo.DEFAULT_CONFIG)["beta"] > 0
    assert grpo._load_yaml(grpo.DEFAULT_CONFIG)["reward_weights"]["task_success"] == 1.0
