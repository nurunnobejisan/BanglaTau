from __future__ import annotations

import pytest
from banglatau.realism.dialects import (
    DIALECT_LEXICON,
    DIALECT_PROFILES,
    apply_dialect,
    detect_dialect_markers,
    dialectize_sentence,
    register_fidelity,
)


def test_apply_dialect_substitutions() -> None:
    sample = "bhai amar koto taka ache"
    assert apply_dialect(sample, "chittagonian") == "bai ar hoto tiya ase"
    assert apply_dialect(sample, "sylheti") == "bai amar koto teka ase"
    assert apply_dialect(sample, "noakhali") == "bai aar hoto tega ase"
    assert apply_dialect(sample, "barishal") == "bhai mor koto taha ase"
    assert apply_dialect(sample, "rajshahi") == "bhai hamar koto taka ache"
    assert apply_dialect(sample, "rangpuri") == "bhai mor koto taka ase"


def test_apply_dialect_rejects_unknown() -> None:
    with pytest.raises(ValueError, match="Unsupported dialect"):
        apply_dialect("hello", "unknown_region")
    assert len(DIALECT_LEXICON) == 6
    assert set(DIALECT_LEXICON) == {"chittagonian", "sylheti", "noakhali", "barishal", "rajshahi", "rangpuri"}


def test_sentence_level_dialectize_and_register_fidelity() -> None:
    text = "bhai, amar koto taka ache?"
    out = dialectize_sentence(text, "chittagonian")
    assert out == "bai, ar hoto tiya ase?"
    scores = detect_dialect_markers(out)
    assert scores["chittagonian"] > 0
    fid = register_fidelity(out, "chittagonian")
    assert fid["matched"] is True
    assert fid["fidelity"] == 1.0
    assert "register" in DIALECT_PROFILES["chittagonian"]
