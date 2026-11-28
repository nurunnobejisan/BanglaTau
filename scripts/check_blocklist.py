"""Fail CI if a rejected real-world brand name appears in tracked content.

``BRANDS_CHECKED.md`` is the audit trail and intentionally lists rejected
names, so it is excluded.  This checker also excludes itself, otherwise its
own blocklist would be a false positive.

Run: ``python scripts/check_blocklist.py``
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP = {
    Path("BRANDS_CHECKED.md"),
    Path("scripts/check_blocklist.py"),
}

# Names rejected in BRANDS_CHECKED.md, plus the real operators noted there.
# Word boundaries avoid accidental substring hits such as "Sonali" in
# "personality".  ``shaplapay`` enforces the exact display form "Shapla Pay".
BLOCKED = (
    "bKash",
    "Nagad",
    "Rocket",
    "Upay",
    "Teletalk",
    "Daraz",
    "Evaly",
    "Sonali",
    "Janata",
    "Agrani",
    "Islami Bank",
    "City Bank",
    "TakaPay",
    "Padma",
    "HaatBazar",
    "shaplapay",
    "Grameenphone",
    "Robi",
    "Banglalink",
)

PATTERNS = tuple(
    (term, re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)) for term in BLOCKED
)


def tracked_text_files() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    paths = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        rel = Path(raw.decode("utf-8"))
        if rel in SKIP:
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        try:
            path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        paths.append(path)
    return paths


def main() -> int:
    findings: list[str] = []
    for path in tracked_text_files():
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        for term, pattern in PATTERNS:
            for match in pattern.finditer(text):
                line_no = text.count("\n", 0, match.start()) + 1
                excerpt = lines[line_no - 1].strip() if line_no <= len(lines) else ""
                findings.append(
                    f"{path.relative_to(ROOT)}:{line_no}: blocked name {term!r}: {excerpt}"
                )

    if findings:
        print("[blocklist] FAIL", file=sys.stderr)
        for finding in sorted(set(findings)):
            print(f"  {finding}", file=sys.stderr)
        return 1

    print(f"[blocklist] ok: {len(BLOCKED)} terms checked, no hits outside BRANDS_CHECKED.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
