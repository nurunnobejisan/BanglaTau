"""PII & secret redaction utilities for BanglaTau transcripts and telemetry."""

from __future__ import annotations

import re

BD_PHONE_RE = re.compile(r"\b01[3-9]\d{8}\b")
PIN_OTP_RE = re.compile(r"(?i)\b(pin|otp|password)\s*[:=]\s*\d{4,6}\b")
API_KEY_RE = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,})\b")


def redact_pii(text: str) -> str:
    """Mask Bangladeshi mobile numbers, PIN/OTP values, and API keys in logs."""
    out = BD_PHONE_RE.sub("01[REDACTED]", text)
    out = PIN_OTP_RE.sub(lambda m: f"{m.group(1)}=[REDACTED]", out)
    out = API_KEY_RE.sub("[REDACTED_KEY]", out)
    return out
