#!/usr/bin/env python3
"""One-command end-to-end health, oracle, lint, and matrix preflight suite for BanglaTau."""

from __future__ import annotations

import subprocess
import sys

CHECKS: list[tuple[str, list[str]]] = [
    ("Ruff Lint", ["uv", "run", "ruff", "check", "."]),
    ("Deterministic Oracle (864 tasks / 17 domains)", ["uv", "run", "banglatau", "oracle", "--all"]),
    ("Leaderboard Build", ["uv", "run", "banglatau", "leaderboard", "build"]),
    ("Matrix Preflight", ["uv", "run", "python", "scripts/run_benchmark_matrix.py", "--preflight"]),
]


def main() -> int:
    for name, cmd in CHECKS:
        print(f"\n=== {name} ===")
        proc = subprocess.run(cmd, check=False)
        if proc.returncode != 0:
            print(f"[FAIL] {name} exited with code {proc.returncode}")
            return proc.returncode
    print("\n[OK] All BanglaTau power checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
