from __future__ import annotations

from banglatau.privacy import redact_pii


def test_redact_pii_masks_phones_pins_and_keys() -> None:
    raw = "Call 01712345678 with pin=1234 and key sk-proj1234567890abcdef"
    redacted = redact_pii(raw)
    assert "01712345678" not in redacted
    assert "1234" not in redacted
    assert "sk-proj1234567890abcdef" not in redacted
    assert "01[REDACTED]" in redacted
    assert "pin=[REDACTED]" in redacted
    assert "[REDACTED_KEY]" in redacted
