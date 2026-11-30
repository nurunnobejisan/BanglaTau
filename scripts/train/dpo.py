"""Phase 6c: DPO starting from the Phase 6b SFT adapter.

Heavy imports are lazy. ``--dry-run`` verifies pair provenance on CPU.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from model_card import file_sha256, write_model_card  # noqa: E402
from sft_logic import read_jsonl  # noqa: E402

DEFAULT_CONFIG = ROOT / "train" / "configs" / "dpo.yaml"


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit("[dpo] PyYAML missing; install '.[train]'") from exc
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def _train(config: dict[str, Any]) -> None:
    """Load TRL + PEFT only on a GPU host."""
    import torch
    from datasets import Dataset
    from peft import PeftConfig, PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import DPOConfig, DPOTrainer

    adapter_dir = _resolve(config.get("sft_adapter_dir", "train/models/sft"))
    peft_cfg = PeftConfig.from_pretrained(str(adapter_dir))
    base = config.get("base_model") or peft_cfg.base_model_name_or_path
    tokenizer = AutoTokenizer.from_pretrained(base)
    model = AutoModelForCausalLM.from_pretrained(
        base, load_in_4bit=True, torch_dtype=torch.bfloat16
    )
    model = PeftModel.from_pretrained(model, str(adapter_dir), is_trainable=True)
    rows = read_jsonl(_resolve("train/dpo/pairs.jsonl"))
    dataset = Dataset.from_list(
        [
            {
                "prompt": row["system"],
                "chosen": row["chosen"],
                "rejected": row["rejected"],
            }
            for row in rows
        ]
    )
    args = DPOConfig(
        output_dir=str(_resolve(config.get("output_dir", "train/models/dpo"))),
        beta=float(config.get("beta", 0.1)),
        learning_rate=float(config.get("learning_rate", 5e-5)),
        num_train_epochs=float(config.get("epochs", 1)),
        per_device_train_batch_size=int(config.get("per_device_batch_size", 1)),
        gradient_accumulation_steps=int(config.get("gradient_accumulation_steps", 8)),
        max_length=int(config.get("max_length", 2048)),
        max_prompt_length=int(config.get("max_prompt_length", 1536)),
        report_to=[],
        seed=int(config.get("seed", 20261129)),
    )
    trainer = DPOTrainer(
        model=model,
        ref_model=None,  # TRL uses the PEFT adapter as an implicit reference
        args=args,
        train_dataset=dataset,
        tokenizer=tokenizer,
        peft_config=None,
    )
    trainer.train()
    trainer.save_model(str(_resolve(config.get("output_dir", "train/models/dpo"))))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--model-card-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    config = _load_yaml(args.config)
    pairs = read_jsonl(_resolve("train/dpo/pairs.jsonl"))
    type_counts = Counter(str(pair.get("pair_type")) for pair in pairs)
    data = {
        "pairs_file": file_sha256(_resolve("train/dpo/pairs.jsonl")),
        "pairs": len(pairs),
        "pair_types": dict(sorted(type_counts.items())),
        "starts_from": str(config.get("sft_adapter_dir")),
        "status": "dry_run" if args.dry_run else "trained",
    }
    out_dir = args.model_card_dir or _resolve(config.get("output_dir", "train/models/dpo"))
    if not args.dry_run:
        _train(config)
    card = write_model_card(
        out_dir,
        stage="dpo",
        base_model=config["base_model"],
        data=data,
        hyperparams={k: v for k, v in config.items() if k != "base_model"},
        seed=int(config.get("seed", 20261129)),
        root=ROOT,
    )
    print(
        json.dumps(
            {"pairs": len(pairs), "dry_run": args.dry_run, "model_card": str(card)},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
