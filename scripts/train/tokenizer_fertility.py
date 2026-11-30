"""Phase 6a: tokenizer fertility and zero-shot command generation.

Measures tokens-per-word on Bangla, Banglish and mixed samples drawn from the
**train** SFT split for the candidate models in ``train/configs/base_models.yaml``.
Only ``tokenizer.json`` files are fetched (free, public); no model weights and
no paid APIs are used.

Zero-shot baselines must run on a train-split dev subset (never the frozen
test set).  This script emits the exact commands to do so once local vLLM
servers are available; it never fabricates baseline numbers.

Usage::

    python scripts/train/tokenizer_fertility.py --emit-commands
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from banglatau.cmi import tokenize  # noqa: E402

DEFAULT_CONFIG = ROOT / "train" / "configs" / "base_models.yaml"
DEFAULT_CACHE = ROOT / "train" / "reports" / "tokenizers"
DEFAULT_REPORT = ROOT / "train" / "reports"


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit(
            "[fertility] PyYAML missing. Install the training extra: "
            "uv pip install -e '.[train]'"
        ) from exc
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _tokenizer_class() -> Any:
    try:
        from tokenizers import Tokenizer
    except ImportError as exc:
        raise SystemExit(
            "[fertility] tokenizers missing. Install: uv pip install -e '.[train]'"
        ) from exc
    return Tokenizer


def _fetch(repo: str, cache: Path) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / f"{repo.replace('/', '__')}.json"
    if not path.exists():
        url = f"https://huggingface.co/{repo}/resolve/main/tokenizer.json"
        print(f"[fertility] downloading {url}", file=sys.stderr)
        with urllib.request.urlopen(url, timeout=60) as response:
            path.write_bytes(response.read())
    return path


def _samples(scripts: list[str], per_script: int) -> dict[str, list[str]]:
    paths = sorted((ROOT / "train" / "sft").glob("*.jsonl"))
    buckets: dict[str, list[str]] = {script: [] for script in scripts}
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            # The core schema has no 'banglish' literal: C2 renders Banglish
            # surface forms while keeping the task script tag as 'bangla'/'mixed'.
            script = "banglish" if row.get("condition") == "C2" else row.get("script")
            if script not in buckets:
                continue
            for message in row.get("messages", []):
                if message.get("role") == "user":
                    buckets[script].append(str(message.get("content") or ""))
                    break
    selected: dict[str, list[str]] = {}
    for script, texts in buckets.items():
        # Deterministic, evenly spaced sample of the available user turns.
        texts = sorted({t for t in texts if t.strip()})
        step = max(1, len(texts) // max(1, per_script))
        selected[script] = texts[::step][:per_script]
    return selected


def measure(path: Path, texts: list[str], tokenizer_cls: Any) -> dict[str, float]:
    tokenizer = tokenizer_cls.from_file(str(path))
    total_tokens = 0
    total_words = 0
    for text in texts:
        ids = tokenizer.encode(text, add_special_tokens=False).ids
        total_tokens += len(ids)
        total_words += len(tokenize(text))
    return {
        "tokens": total_tokens,
        "words": total_words,
        "tokens_per_word": round(total_tokens / max(1, total_words), 4),
    }


def zero_shot_commands(config: dict[str, Any], report_dir: Path) -> list[str]:
    zero = config.get("zero_shot") or {}
    sim = zero.get("simulator", "hosted_vllm/fixed-simulator")
    limit = zero.get("dev_tasks_per_domain", 20)
    trials = zero.get("trials", 1)
    conditions = ",".join(zero.get("conditions", ["C0", "C1", "C2", "C3"]))
    commands: list[str] = []
    for candidate in config.get("candidates", []):
        out = report_dir / "zero_shot" / candidate["name"]
        commands.append(
            "BANGLATAU_DOMAINS=$PWD/train/domains HOSTED_VLLM_API_BASE=$HOSTED_VLLM_API_BASE "
            "banglatau run-suite "
            f"--agent hosted_vllm/{candidate['served_name']} --user {sim} "
            f"--trials {trials} --limit {limit} --conditions {conditions} "
            f"--out-dir {out}"
        )
    return commands


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--samples-per-script", type=int, default=None)
    parser.add_argument(
        "--emit-commands",
        action="store_true",
        help="print zero-shot commands for the train dev subset",
    )
    parser.add_argument("--skip-download", action="store_true")
    args = parser.parse_args(argv)

    config = _load_yaml(args.config)
    per_script = args.samples_per_script or int(
        (config.get("samples") or {}).get("per_script", 150)
    )
    scripts = list((config.get("samples") or {}).get("scripts", ["bangla", "banglish", "mixed"]))
    texts = _samples(scripts, per_script)
    tokenizer_cls = _tokenizer_class()
    rows: list[dict[str, Any]] = []
    for candidate in config.get("candidates", []):
        repo = candidate["tokenizer_repo"]
        path = None if args.skip_download else _fetch(repo, args.cache_dir)
        if path is None or not path.exists():
            path = args.cache_dir / f"{repo.replace('/', '__')}.json"
        if not path.exists():
            rows.append(
                {
                    "name": candidate["name"],
                    "repo": repo,
                    "status": "not_measured",
                    "reason": f"tokenizer.json not cached at {path}",
                }
            )
            continue
        entry: dict[str, Any] = {"name": candidate["name"], "repo": repo, "status": "measured"}
        for script in scripts:
            entry[script] = measure(path, texts[script], tokenizer_cls)
        rows.append(entry)

    commands = zero_shot_commands(config, args.report_dir)
    report = {
        "note": "Fertility measured on BanglaTau-Train SFT user turns only; "
        "zero-shot baselines use the train-split dev subset, never the frozen test set.",
        "samples_per_script": per_script,
        "fertility": rows,
        "zero_shot": {
            "status": "not_measured",
            "reason": "no local vLLM model server or weights available in this environment",
            "commands": commands,
        },
    }
    args.report_dir.mkdir(parents=True, exist_ok=True)
    out = args.report_dir / "tokenizer_fertility.json"
    out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    lines = [
        "| model | bangla | banglish | mixed |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in rows:
        if row["status"] == "measured":
            lines.append(
                "| {name} | {bangla} | {banglish} | {mixed} |".format(
                    name=row["name"],
                    **{s: row[s]["tokens_per_word"] for s in scripts},
                )
            )
        else:
            lines.append(f"| {row['name']} | not measured | not measured | not measured |")
    (args.report_dir / "tokenizer_fertility.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(json.dumps({"report": str(out), "models": len(rows)}, ensure_ascii=False))
    if args.emit_commands:
        for command in commands:
            print(command)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
