"""Bengali numeral & currency normalizer for deterministic fee/number evaluation."""

from __future__ import annotations

import re

BN_TO_EN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
CURRENCY_RE = re.compile(r"(?:৳|টাকা|\btaka\b|\btk\b)", re.IGNORECASE)


def normalize_numerals_and_currency(text: str) -> str:
    """Convert Bengali digits to ASCII and normalize currency markers to BDT."""
    out = text.translate(BN_TO_EN_DIGITS)
    out = CURRENCY_RE.sub("BDT", out)
    return re.sub(r"\s+", " ", out).strip()
