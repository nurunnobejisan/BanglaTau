"""Phase 5: build DPO preference pairs from gold SFT + Phase 4 failures.

CPU-only and deterministic.  Real teacher trajectories are optional: when
``train/rejection/`` is absent, rejected samples are programmatic corruptions
of the gold trajectories (see ``dpo_logic.py``).

Usage::

    python scripts/train/build_dpo.py [--sft-dir train/sft] [--out-dir train/dpo]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import dpo_logic  # noqa: E402


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sft-dir", type=Path, default=ROOT / "train" / "sft")
    parser.add_argument("--rejection-dir", type=Path, default=ROOT / "train" / "rejection")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "train" / "dpo")
    args = parser.parse_args(argv)

    samples: list[dict[str, Any]] = []
    for path in sorted(args.sft_dir.glob("*.jsonl")):
        samples.extend(_read_jsonl(path))
    if not samples:
        raise SystemExit("[dpo] no SFT samples found; run export_sft.py first")

    rejected_rows = _read_jsonl(args.rejection_dir / "failed.jsonl")
    accepted_rows = _read_jsonl(args.rejection_dir / "accepted.jsonl")
    pairs, stats = dpo_logic.build_pairs(
        samples, failures=rejected_rows, accepted=accepted_rows
    )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / "pairs.jsonl"
    out.write_text(
        "".join(json.dumps(pair, ensure_ascii=False, sort_keys=True) + "\n" for pair in pairs),
        encoding="utf-8",
    )
    stats["total_pairs"] = len(pairs)
    (args.out_dir / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"pairs": len(pairs), "stats": stats}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
