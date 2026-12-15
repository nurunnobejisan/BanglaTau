#!/usr/bin/env python3
"""Stream, clean, deduplicate, and decontaminate Bengali web corpora for BanglaTau training.

Streams from HuggingFace datasets (e.g., FineWeb-2 `ben_Beng` + Bengali Wikipedia)
without downloading multi-terabyte archives, normalizes Unicode, filters noise,
decontaminates against frozen `domains/*/tasks.jsonl`, and writes `train/data/general_bangla.jsonl`.

Usage:
  pip install datasets
  uv run python scripts/train/prepare_web_corpus.py --max-samples 50000 --format sft
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections.abc import Iterator
from pathlib import Path

BENGALI_CHAR_RE = re.compile(r"[\u0980-\u09FF]")
WHITESPACE_RE = re.compile(r"\s+")

# Named corpus sizes used by the Colab T4 SFT/DPO configs in
# ``train/configs/t4_unsloth_sft_*.yaml``. Keeping the sizes here means the
# configs and the data builder cannot drift apart.
CORPUS_PRESETS: dict[str, int] = {
    "dev": 50_000,
    "200k": 200_000,
    "1m": 1_000_000,
}

DATA_DIR = Path("train/data")


def resolve_preset(preset: str) -> tuple[int, Path]:
    """Map a preset name to ``(max_samples, default_output_path)``."""
    try:
        max_samples = CORPUS_PRESETS[preset]
    except KeyError:
        raise ValueError(
            f"Unknown preset {preset!r}. Choose from: {sorted(CORPUS_PRESETS)}"
        ) from None
    filename = "general_bangla.jsonl" if preset == "dev" else f"general_bangla_{preset}.jsonl"
    return max_samples, DATA_DIR / filename


def load_test_ngrams(domains_dir: Path, n: int = 8) -> set[tuple[str, ...]]:
    """Extract word n-grams from frozen test tasks to prevent benchmark leakage."""
    ngrams: set[tuple[str, ...]] = set()
    for tasks_file in domains_dir.glob("*/tasks.jsonl"):
        with tasks_file.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                task = json.loads(line)
                texts = [str(task.get("instructions", ""))]
                texts.extend(str(x) for x in task.get("required_outputs", []))
                for txt in texts:
                    words = WHITESPACE_RE.sub(" ", txt.strip().lower()).split()
                    for i in range(len(words) - n + 1):
                        ngrams.add(tuple(words[i : i + n]))
    return ngrams


def is_contaminated(text: str, test_ngrams: set[tuple[str, ...]], n: int = 8) -> bool:
    if not test_ngrams:
        return False
    words = WHITESPACE_RE.sub(" ", text.strip().lower()).split()
    return any(tuple(words[i : i + n]) in test_ngrams for i in range(len(words) - n + 1))


def clean_bengali_text(text: str, min_chars: int = 120, min_bn_ratio: float = 0.4) -> str | None:
    """Normalize Unicode NFC, collapse whitespace, and filter non-Bengali/short noise."""
    norm = unicodedata.normalize("NFC", text)
    norm = WHITESPACE_RE.sub(" ", norm).strip()
    if len(norm) < min_chars:
        return None
    bn_chars = len(BENGALI_CHAR_RE.findall(norm))
    if (bn_chars / len(norm)) < min_bn_ratio:
        return None
    return norm


def stream_sources(sources: list[str]) -> Iterator[dict[str, str]]:
    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise SystemExit(
            "Missing `datasets` package. Install it first: uv pip install datasets"
        ) from exc

    for src in sources:
        if src == "fineweb2":
            ds = load_dataset(
                "HuggingFaceFW/fineweb-2", name="ben_Beng", split="train", streaming=True
            )
            for row in ds:
                yield {"source": "fineweb2", "text": str(row.get("text", ""))}
        elif src == "wikipedia":
            ds = load_dataset(
                "wikimedia/wikipedia", name="20231101.bn", split="train", streaming=True
            )
            for row in ds:
                yield {"source": "wikipedia", "text": str(row.get("text", ""))}
        else:
            raise ValueError(f"Unknown source '{src}'. Choose from: fineweb2, wikipedia")


def format_record(text: str, source: str, fmt: str) -> dict[str, object]:
    if fmt == "raw":
        return {"text": text, "source": source}
    # SFT chat format compatible with train/configs/sft.yaml
    split_idx = min(len(text) // 3, 200)
    prompt = f"নিচের বাংলা অনুচ্ছেদটি সম্পূর্ণ করো:\n{text[:split_idx]}"
    completion = text[split_idx:].strip() or text
    return {
        "messages": [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": completion},
        ],
        "source": source,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Prepare clean, decontaminated Bengali web corpus."
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        default=["fineweb2", "wikipedia"],
        choices=["fineweb2", "wikipedia"],
    )
    parser.add_argument("--max-samples", type=int, default=None)
    parser.add_argument(
        "--preset",
        choices=sorted(CORPUS_PRESETS),
        default=None,
        help="Named corpus size; sets --max-samples and the default --out path.",
    )
    parser.add_argument("--format", choices=["sft", "raw"], default="sft")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--domains-dir", type=Path, default=Path("domains"))
    args = parser.parse_args(argv)

    max_samples = CORPUS_PRESETS["dev"] if args.max_samples is None else args.max_samples
    out = args.out
    if args.preset is not None:
        preset_samples, preset_out = resolve_preset(args.preset)
        if args.max_samples is None:
            max_samples = preset_samples
        if out is None:
            out = preset_out
    if out is None:
        out = DATA_DIR / "general_bangla.jsonl"

    test_ngrams = load_test_ngrams(args.domains_dir)
    out.parent.mkdir(parents=True, exist_ok=True)

    seen_hashes: set[str] = set()
    kept = 0
    dropped_contam = 0

    with out.open("w", encoding="utf-8") as f:
        for item in stream_sources(args.sources):
            if kept >= max_samples:
                break
            cleaned = clean_bengali_text(item["text"])
            if cleaned is None:
                continue
            digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
            if digest in seen_hashes:
                continue
            if is_contaminated(cleaned, test_ngrams):
                dropped_contam += 1
                continue
            seen_hashes.add(digest)
            rec = format_record(cleaned, item["source"], args.format)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            kept += 1

    print(f"Wrote {kept} clean samples to {out} (dropped {dropped_contam} contaminated).")


if __name__ == "__main__":
    main()
