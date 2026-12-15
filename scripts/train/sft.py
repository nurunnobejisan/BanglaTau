"""Phase 6b: LoRA/QLoRA SFT with assistant-only loss.

GPU code is lazy; ``--dry-run`` builds the data plan, mask and model card on
CPU so the whole pipeline is testable without torch/transformers.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import sft_logic as sl  # noqa: E402
from chat_template import to_openai_calls, to_openai_tools  # noqa: E402
from model_card import file_sha256, write_model_card  # noqa: E402

DEFAULT_CONFIG = ROOT / "train" / "configs" / "sft.yaml"


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit("[sft] PyYAML missing; install '.[train]'") from exc
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def _prepare(config: dict[str, Any], *, dry_run: bool) -> dict[str, Any]:
    mix = config.get("mix") or {}
    sft_dir = config.get("sft_dir", "train/sft")
    gold = sl.read_jsonl(_resolve(f"{sft_dir}/mfs.jsonl"))
    for name in ("fcommerce", "bank", "telecom", "utility_bill", "rideshare", "eticket"):
        gold.extend(sl.read_jsonl(_resolve(f"{sft_dir}/{name}.jsonl")))
    # Phase 4 accepted trajectories, when a real teacher has been run.
    gold.extend(sl.read_jsonl(_resolve("train/rejection/accepted.jsonl")))
    oversample = int(config.get("oversample_c2_c3", 1))
    if oversample > 1:
        expanded: list[dict[str, Any]] = []
        for row in gold:
            repeat = oversample if row.get("condition") in {"C2", "C3"} else 1
            for _ in range(repeat):
                expanded.append(row)
        gold = expanded
    general_bangla = sl.read_jsonl(_resolve(mix.get("general_bangla_path", "")))
    general_tools = sl.read_jsonl(_resolve(mix.get("general_tools_path", "")))
    weights = {
        "banglatau": float(mix.get("banglatau_weight", 1.0)),
        "general_bangla": float(mix.get("general_bangla_weight", 0.0)),
        "general_tools": float(mix.get("general_tools_weight", 0.0)),
    }
    rows, mix_record = sl.build_mix(
        gold,
        general_bangla=general_bangla,
        general_tools=general_tools,
        weights=weights,
        max_samples=config.get("max_samples"),
    )
    if config.get("cmi_curriculum"):
        rows = sl.order_by_cmi(rows, ascending=True)
    if config.get("paired_conditions"):
        rows = sl.group_paired_conditions(rows, enabled=True)
    batches = sl.make_batches(rows, int(config.get("per_device_batch_size", 2)))
    return {
        "rows": rows,
        "mix": mix_record,
        "batches": len(batches),
        "license_notes": {
            "banglatau": "BanglaTau-Train synthetic data (this repository)",
            "general_bangla": mix.get("general_bangla_license", "not included"),
            "general_tools": mix.get("general_tools_license", "not included"),
        },
    }


def _mask_report(tokenizer: Any, prepared: dict[str, Any]) -> dict[str, Any]:
    rows = prepared["rows"]
    if not rows:
        return {"status": "not_measured", "reason": "no rows"}
    row = rows[0]
    tools = [{"type": "function", "function": {"name": name}} for name in row.get("tool_names", [])]
    messages = [
        {"role": "system", "content": row.get("system", "")},
        *row["messages"],
    ]
    labels = sl.assistant_token_mask(tokenizer, messages, to_openai_tools(tools))
    return {
        "status": "measured",
        "first_sample_tokens": len(labels),
        "assistant_tokens": sum(labels),
        "supervision_fraction": round(sum(labels) / max(1, len(labels)), 4),
    }


def _to_native_messages(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert abstract tool_calls in an SFT row into OpenAI format for chat_template."""
    out: list[dict[str, Any]] = [{"role": "system", "content": row.get("system", "")}]
    for msg in row["messages"]:
        converted = dict(msg)
        if converted.get("tool_calls"):
            converted["tool_calls"] = to_openai_calls(converted["tool_calls"])
        out.append(converted)
    return out


def _train(config: dict[str, Any], prepared: dict[str, Any]) -> None:
    """Load heavy deps only on a GPU host."""
    rows = prepared["rows"]
    output_dir = str(_resolve(config.get("output_dir", "train/models/sft")))
    max_length = int(config.get("max_length", 2048))
    use_unsloth = bool(config.get("use_unsloth", False))

    if use_unsloth:
        from datasets import Dataset
        from trl import SFTConfig, SFTTrainer
        from unsloth import FastLanguageModel, is_bfloat16_supported
        from unsloth.chat_templates import train_on_responses_only

        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=config["base_model"],
            max_seq_length=max_length,
            dtype=None,
            load_in_4bit=bool(config.get("load_in_4bit", True)),
        )
        model = FastLanguageModel.get_peft_model(
            model,
            r=int(config.get("lora_r", 32)),
            target_modules=list(
                config.get(
                    "target_modules",
                    [
                        "q_proj",
                        "k_proj",
                        "v_proj",
                        "o_proj",
                        "gate_proj",
                        "up_proj",
                        "down_proj",
                    ],
                )
            ),
            lora_alpha=int(config.get("lora_alpha", 64)),
            lora_dropout=float(config.get("lora_dropout", 0.0)),
            bias="none",
            use_gradient_checkpointing="unsloth",
            random_state=int(config.get("seed", 20261129)),
        )
        texts = [
            tokenizer.apply_chat_template(
                _to_native_messages(row),
                tools=to_openai_tools(
                    [
                        {"type": "function", "function": {"name": n}}
                        for n in row.get("tool_names", [])
                    ]
                ),
                tokenize=False,
                add_generation_prompt=False,
            )
            for row in rows
        ]
        dataset = Dataset.from_dict({"text": texts})
        import inspect

        sft_cfg_params = inspect.signature(SFTConfig.__init__).parameters
        sft_cfg_kwargs: dict[str, Any] = {
            "output_dir": output_dir,
            "dataset_text_field": "text",
            "packing": False,
            "per_device_train_batch_size": int(config.get("per_device_batch_size", 2)),
            "gradient_accumulation_steps": int(config.get("gradient_accumulation_steps", 8)),
            "warmup_ratio": float(config.get("warmup_ratio", 0.05)),
            "num_train_epochs": float(config.get("epochs", 2)),
            "learning_rate": float(config.get("learning_rate", 1.5e-4)),
            "fp16": not is_bfloat16_supported(),
            "bf16": is_bfloat16_supported(),
            "logging_steps": 10,
            "save_strategy": "epoch",
            "optim": "adamw_8bit",
            "weight_decay": 0.01,
            "lr_scheduler_type": "cosine",
            "seed": int(config.get("seed", 20261129)),
            "report_to": [],
        }
        if "max_seq_length" in sft_cfg_params:
            sft_cfg_kwargs["max_seq_length"] = max_length
        elif "max_length" in sft_cfg_params:
            sft_cfg_kwargs["max_length"] = max_length
        if "eos_token" in sft_cfg_params:
            sft_cfg_kwargs["eos_token"] = tokenizer.eos_token
        sft_cfg_kwargs = {k: v for k, v in sft_cfg_kwargs.items() if k in sft_cfg_params}

        trainer = SFTTrainer(
            model=model,
            processing_class=tokenizer,
            train_dataset=dataset,
            args=SFTConfig(**sft_cfg_kwargs),
        )
        trainer = train_on_responses_only(
            trainer,
            instruction_part=str(config.get("instruction_part", "<|im_start|>user\n")),
            response_part=str(config.get("response_part", "<|im_start|>assistant\n")),
        )
        trainer.train()
        model.save_pretrained(output_dir)
        tokenizer.save_pretrained(output_dir)
        return

    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        DataCollatorForSeq2Seq,
        Trainer,
        TrainingArguments,
    )

    base = config["base_model"]
    tokenizer = AutoTokenizer.from_pretrained(base, trust_remote_code=False)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    input_ids: list[list[int]] = []
    labels: list[list[int]] = []
    for row in rows:
        messages = _to_native_messages(row)
        tools = [{"type": "function", "function": {"name": n}} for n in row.get("tool_names", [])]
        ids = tokenizer.apply_chat_template(
            messages, tools=tools, tokenize=True, add_generation_prompt=False
        )
        ids = list(ids)[:max_length]
        mask = sl.assistant_token_mask(tokenizer, messages, tools)[: len(ids)]
        if len(mask) != len(ids):
            mask = [0] * len(ids)  # conservative: never supervise misaligned tokens
        input_ids.append(ids)
        labels.append([tok if lab else -100 for tok, lab in zip(ids, mask, strict=True)])
    encoded = {"input_ids": input_ids, "attention_mask": [[1] * len(ids) for ids in input_ids]}

    class _DS:
        def __len__(self) -> int:
            return len(encoded["input_ids"])

        def __getitem__(self, idx: int) -> dict[str, Any]:
            return {
                "input_ids": encoded["input_ids"][idx],
                "attention_mask": encoded["attention_mask"][idx],
                "labels": labels[idx],
            }

    from torch.utils.data import Dataset as TorchDataset

    class DS(TorchDataset, _DS):
        pass

    model = AutoModelForCausalLM.from_pretrained(
        base,
        load_in_4bit=bool(config.get("load_in_4bit", True)),
        torch_dtype=torch.bfloat16 if config.get("bf16") else None,
    )
    model = get_peft_model(
        model,
        LoraConfig(
            r=int(config.get("lora_r", 16)),
            lora_alpha=int(config.get("lora_alpha", 32)),
            lora_dropout=float(config.get("lora_dropout", 0.05)),
            target_modules=list(config.get("target_modules", [])),
            task_type="CAUSAL_LM",
        ),
    )
    args = TrainingArguments(
        output_dir=output_dir,
        learning_rate=float(config.get("learning_rate", 2e-4)),
        num_train_epochs=float(config.get("epochs", 2)),
        per_device_train_batch_size=int(config.get("per_device_batch_size", 2)),
        gradient_accumulation_steps=int(config.get("gradient_accumulation_steps", 8)),
        warmup_ratio=float(config.get("warmup_ratio", 0.03)),
        bf16=bool(config.get("bf16", True)),
        seed=int(config.get("seed", 20261129)),
        report_to=[],
    )
    collator = DataCollatorForSeq2Seq(tokenizer=tokenizer, padding=True, label_pad_token_id=-100)
    trainer = Trainer(model=model, args=args, train_dataset=DS(), data_collator=collator)
    trainer.train()
    trainer.save_model(output_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--model-card-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    config = _load_yaml(args.config)
    prepared = _prepare(config, dry_run=args.dry_run)
    out_dir = args.model_card_dir or _resolve(config.get("output_dir", "train/models/sft"))
    sft_dir = config.get("sft_dir", "train/sft")
    data = {
        "sources": {
            "sft": file_sha256(_resolve(f"{sft_dir}/stats.json")),
            "sft_rows": len(prepared["rows"]),
        },
        "mix": prepared["mix"],
        "license_notes": prepared["license_notes"],
        "cmi_curriculum": bool(config.get("cmi_curriculum")),
        "status": "dry_run" if args.dry_run else "trained",
    }
    if args.dry_run:
        try:
            from tokenizers import Tokenizer

            tok = Tokenizer.from_file(
                str(_resolve("train/reports/tokenizers/Qwen__Qwen2.5-7B-Instruct.json"))
            )
            data["mask"] = _mask_report(tok, prepared)
        except Exception as exc:  # cache not downloaded -> explicitly unmeasured
            data["mask"] = {
                "status": "not_measured",
                "reason": f"tokenizer unavailable: {type(exc).__name__}",
            }
        card = write_model_card(
            out_dir,
            stage="sft",
            base_model=config["base_model"],
            data=data,
            hyperparams={k: v for k, v in config.items() if k not in {"mix"}},
            seed=int(config.get("seed", 20261129)),
            root=ROOT,
        )
        print(
            json.dumps(
                {"dry_run": True, "model_card": str(card), "rows": len(prepared["rows"])},
                ensure_ascii=False,
            )
        )
        return 0
    _train(config, prepared)
    card = write_model_card(
        out_dir,
        stage="sft",
        base_model=config["base_model"],
        data=data,
        hyperparams={k: v for k, v in config.items() if k not in {"mix"}},
        seed=int(config.get("seed", 20261129)),
        root=ROOT,
    )
    print(json.dumps({"trained": True, "model_card": str(card)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
