"""Regional Bangla dialect lexicon profiles for BanglaTau realism engine."""

from __future__ import annotations

DIALECT_LEXICON: dict[str, dict[str, str]] = {
    "chittagonian": {
        "kemon": "ken",
        "taka": "tiya",
        "ache": "ase",
        "koto": "hoto",
        "bhai": "bai",
        "amar": "ar",
    },
    "sylheti": {
        "kemon": "kila",
        "taka": "teka",
        "ache": "ase",
        "koto": "koto",
        "bhai": "bai",
        "amar": "amar",
    },
    "noakhali": {
        "kemon": "kemon",
        "taka": "tega",
        "ache": "ase",
        "koto": "hoto",
        "bhai": "bai",
        "amar": "aar",
    },
    "barishal": {
        "kemon": "kemon",
        "taka": "taha",
        "ache": "ase",
        "koto": "koto",
        "bhai": "bhai",
        "amar": "mor",
    },
    "rajshahi": {
        "kemon": "kemon",
        "taka": "taka",
        "ache": "ache",
        "koto": "koto",
        "bhai": "bhai",
        "amar": "hamar",
    },
}


def apply_dialect(text: str, dialect: str) -> str:
    """Apply regional Banglish lexical substitutions for a supported dialect."""
    mapping = DIALECT_LEXICON.get(dialect.lower())
    if not mapping:
        raise ValueError(f"Unsupported dialect '{dialect}'. Choose from: {sorted(DIALECT_LEXICON)}")
    words = text.split()
    return " ".join(mapping.get(w.lower(), w) for w in words)
