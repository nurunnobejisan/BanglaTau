"""Fail CI if a rejected real-world brand name appears in synthetic benchmark or train data.

``tests/test_cmi.py`` and ``tests/data/cmi_gold.jsonl`` intentionally test NER on
real-world entities and are outside the synthetic corpus scan roots.
Case-sensitive entries distinguish rejected display names (``ShaplaPay``,
``Padma Bank``) from allowed code identifiers (``method="shaplapay"``) or
disjoint synthetic OOD utilities (``Padma Grid``).

Run: ``python scripts/check_blocklist.py``
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCAN_ROOTS = (
    ROOT / "domains",
    ROOT / "eval",
    ROOT / "train" / "domains",
    ROOT / "train" / "tasks",
)

CASE_INSENSITIVE_BLOCKED = (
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
    "Padma Bank",
    "HaatBazar",
    "Grameenphone",
    "Robi",
    "Banglalink",
)

CASE_SENSITIVE_BLOCKED = ("ShaplaPay",)

BLOCKED = CASE_INSENSITIVE_BLOCKED + CASE_SENSITIVE_BLOCKED

PATTERNS = tuple(
    [(term, re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)) for term in CASE_INSENSITIVE_BLOCKED]
    + [(term, re.compile(rf"\b{re.escape(term)}\b")) for term in CASE_SENSITIVE_BLOCKED]
)


def scan_paths(roots: tuple[Path, ...] = SCAN_ROOTS) -> list[str]:
    """Return blocklist findings across all synthetic domain and train task files."""
    findings: list[str] = []
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            if path.name.startswith(".") or "__pycache__" in path.parts:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            lines = text.splitlines()
            for term, pattern in PATTERNS:
                for match in pattern.finditer(text):
                    line_no = text.count("\n", 0, match.start()) + 1
                    excerpt = lines[line_no - 1].strip() if line_no <= len(lines) else ""
                    rel = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
                    findings.append(f"{rel}:{line_no}: blocked name {term!r}: {excerpt}")
    return sorted(set(findings))


def main() -> int:
    findings = scan_paths()
    if findings:
        print("[blocklist] FAIL", file=sys.stderr)
        for finding in findings:
            print(f"  {finding}", file=sys.stderr)
        return 1
    print(f"[blocklist] ok: {len(BLOCKED)} terms checked, no hits in synthetic corpora")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
