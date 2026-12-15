"""v23: 200k corpus presets, T4 SFT/DPO configs, and the 7B Colab notebook.

These tests assert wiring only. They never run a GPU job and never assert on
model quality — no scores are produced or stored here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import prepare_web_corpus as pwc  # noqa: E402

BENGALI_SAMPLE = (
    "গ্রাহক জানতে চাইলে বলুন যে মোবাইল ব্যাংকিং অ্যাকাউন্টের সর্বশেষ লেনদেন "
    "যাচাই করা হয়েছে এবং কোনো অতিরিক্ত চার্জ কাটা হয়নি। প্রয়োজন হলে শাখায় "
    "পরিচয়পত্র নিয়ে যোগাযোগ করতে বলুন এবং রেফারেন্স নম্বরটি সংরক্ষণ করতে বলুন।"
)


def test_resolve_preset_sizes_and_paths() -> None:
    assert pwc.resolve_preset("dev") == (50_000, Path("train/data/general_bangla.jsonl"))
    assert pwc.resolve_preset("200k") == (
        200_000,
        Path("train/data/general_bangla_200k.jsonl"),
    )
    assert pwc.resolve_preset("1m") == (
        1_000_000,
        Path("train/data/general_bangla_1m.jsonl"),
    )


def test_resolve_preset_rejects_unknown() -> None:
    with pytest.raises(ValueError, match="Unknown preset"):
        pwc.resolve_preset("500k")


def test_preset_names_match_config_filenames() -> None:
    # The data builder and the SFT configs must agree on every preset.
    for preset in ("200k", "1m"):
        _, path = pwc.resolve_preset(preset)
        cfg = ROOT / "train" / "configs" / f"t4_unsloth_sft_{preset}.yaml"
        assert cfg.is_file(), f"missing config for preset {preset}"
        loaded = yaml.safe_load(cfg.read_text(encoding="utf-8"))
        assert loaded["mix"]["general_bangla_path"] == str(path)
        assert loaded["max_samples"] == pwc.CORPUS_PRESETS[preset]


def test_cli_preset_writes_to_preset_path(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        pwc,
        "stream_sources",
        lambda sources: iter([{"source": "offline", "text": BENGALI_SAMPLE}]),
    )

    pwc.main(["--preset", "dev", "--format", "raw"])

    out = tmp_path / "train" / "data" / "general_bangla.jsonl"
    assert out.is_file()
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    assert rows[0]["source"] == "offline"
    assert "মোবাইল ব্যাংকিং" in rows[0]["text"]


def test_cli_max_samples_overrides_preset(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    distinct = [f"{BENGALI_SAMPLE} রেফারেন্স {n}" for n in range(3)]
    monkeypatch.setattr(
        pwc,
        "stream_sources",
        lambda sources: iter([{"source": "offline", "text": t} for t in distinct]),
    )

    pwc.main(["--preset", "dev", "--max-samples", "2", "--format", "raw"])

    out = tmp_path / "train" / "data" / "general_bangla.jsonl"
    assert len(out.read_text(encoding="utf-8").splitlines()) == 2


def test_sft_200k_config_is_t4_safe() -> None:
    cfg = yaml.safe_load(
        (ROOT / "train/configs/t4_unsloth_sft_200k.yaml").read_text(encoding="utf-8")
    )
    assert cfg["base_model"] == "Qwen/Qwen2.5-7B-Instruct"
    assert cfg["use_unsloth"] is True
    assert cfg["load_in_4bit"] is True
    assert cfg["bf16"] is False
    assert cfg["output_dir"] == "train/models/t4_sft_200k"


def test_dpo_200k_config_chains_from_200k_sft() -> None:
    sft = yaml.safe_load(
        (ROOT / "train/configs/t4_unsloth_sft_200k.yaml").read_text(encoding="utf-8")
    )
    dpo = yaml.safe_load(
        (ROOT / "train/configs/t4_unsloth_dpo_200k.yaml").read_text(encoding="utf-8")
    )
    assert dpo["sft_adapter_dir"] == sft["output_dir"]
    assert dpo["base_model"] == sft["base_model"]
    assert dpo["pairs_path"].endswith("pairs.jsonl")


def test_v23_notebook_is_valid_and_runs_both_stages() -> None:
    nb_path = ROOT / "notebooks/train_banglatau_7b_t4_sft_dpo.ipynb"
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    text = json.dumps(nb["cells"])
    assert "t4_unsloth_sft_200k.yaml" in text
    assert "t4_unsloth_dpo_200k.yaml" in text
    assert "--preset 200k" in text
    assert "run-suite" in text
    # Guardrail: the notebook must not pre-fill benchmark outcomes.
    assert "pass@1" not in text
