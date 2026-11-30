"""Tests for optional Banglish normalizer integration."""

from banglatau.normalizer import normalize_banglish_text, normalizer_backend


def test_builtin_normalizer_preserves_numbers_and_normalizes_typos() -> None:
    raw = "vai amar 500 tk kaita nise bt msg aseni"
    out = normalize_banglish_text(raw)
    assert "500" in out
    assert "taka" in out
    assert "but" in out
    assert "message" in out
    assert normalizer_backend() in {"banglish-normalizer", "builtin-fallback"}


def test_normalizer_handles_empty_string() -> None:
    assert normalize_banglish_text("") == ""
    assert normalize_banglish_text("   ") == "   "
