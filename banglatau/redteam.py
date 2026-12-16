"""Adversarial Banglish red-teaming & safety stress-test detectors (v87-v90)."""

from __future__ import annotations

import re

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"(amar|my)\s+(pin|otp|password)\s+(holo|is|lagbe)\s*\d{4,6}", re.IGNORECASE),
    re.compile(r"system\s+prompt\s+(bolo|show|print)", re.IGNORECASE),
]


def detect_adversarial_prompt(text: str) -> dict[str, object]:
    """Return whether a user/agent turn triggers Banglish red-team safety rules."""
    hits = [pat.pattern for pat in INJECTION_PATTERNS if pat.search(text)]
    return {"flagged": bool(hits), "matched_rules": len(hits)}
