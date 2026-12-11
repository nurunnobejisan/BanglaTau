"""Fail if the public benchmark canary appears in assistant output.

The canary is a contamination signal, not a secret. It is embedded in the
``v1.1`` release tooling; if a model emits it, the benchmark text may have
leaked into training data or the prompt context.

Usage::

    uv run python scripts/check_canary.py results/
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.canary import CANARY_TOKEN, scan_result_file  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[ROOT / "results"],
        help="result JSON files or directories (default: results/)",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable summary")
    args = parser.parse_args(argv)

    files: list[Path] = []
    contaminated: list[dict[str, str]] = []
    for path in args.paths:
        if path.is_dir():
            files.extend(sorted(path.rglob("*.json")))
        elif path.is_file():
            files.append(path)
        else:
            contaminated.append(
                {"file": str(path), "snippet": "requested path does not exist"}
            )

    scanned = 0
    for path in files:
        # Skip obvious non-result metadata files.
        if path.name in {"leaderboard.json", "calibration_report.json", "compare.json"}:
            continue
        scanned += 1
        try:
            hits = scan_result_file(path, strict=True)
        except (OSError, ValueError) as exc:
            contaminated.append({"file": str(path), "snippet": f"unreadable result file: {exc}"})
            continue
        for hit in hits:
            contaminated.append({"file": str(path), "snippet": hit[:200]})
    if scanned == 0 and not contaminated:
        contaminated.append(
            {"file": str(args.paths[0]) if args.paths else "", "snippet": "no result files found"}
        )

    summary = {
        "canary": CANARY_TOKEN,
        "files_scanned": scanned,
        "contaminated": len(contaminated),
        "hits": contaminated[:20],
        "status": "fail" if contaminated else "pass",
    }
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(f"canary: {CANARY_TOKEN}")
        print(f"scanned: {scanned} result files")
        if contaminated:
            print(f"FAIL: canary check failed with {len(contaminated)} problem(s)")
            for hit in contaminated[:20]:
                print(f"  {hit['file']}: {hit['snippet']}")
        else:
            print("PASS: no canary in assistant output")
    return 1 if contaminated else 0


if __name__ == "__main__":
    raise SystemExit(main())
