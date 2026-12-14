from __future__ import annotations

import pytest
from banglatau.realism.dialects import DIALECT_LEXICON, apply_dialect


def test_apply_dialect_substitutions() -> None:
    sample = "bhai amar koto taka ache"
    assert apply_dialect(sample, "chittagonian") == "bai ar hoto tiya ase"
    assert apply_dialect(sample, "sylheti") == "bai amar koto teka ase"
    assert apply_dialect(sample, "noakhali") == "bai aar hoto tega ase"
    assert apply_dialect(sample, "barishal") == "bhai mor koto taha ase"
    assert apply_dialect(sample, "rajshahi") == "bhai hamar koto taka ache"


def test_apply_dialect_rejects_unknown() -> None:
    with pytest.raises(ValueError, match="Unsupported dialect"):
        apply_dialect("hello", "unknown_region")
    assert len(DIALECT_LEXICON) == 5
