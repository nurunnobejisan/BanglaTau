"""Regional dialect phrasing packs & telephony acoustic profiles (`v8.0`).

These are **synthetic approximations for robustness testing**, not linguistic references. Entries are
intentionally conservative, and every pack should be reviewed by native speakers before publication.
Entity phrases (phones, amounts, IDs, addresses) are never dialectized, so ground truth stays exact.

This module is a sibling of `banglatau.realism.lexicon`/`engine` and does not modify them, which keeps
the frozen condition fingerprint unchanged.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass

__all__ = [
    "ACOUSTIC_PROFILES",
    "DIALECTS",
    "AcousticProfile",
    "apply_acoustic_profile",
    "dialectize",
]

# standard-form token -> dialect-form token (whole-token substitution)
DIALECTS: dict[str, dict[str, str]] = {
    "bn-dhaka": {"বলছি": "কইতাছি", "যাচ্ছি": "যাইতাছি", "করছি": "করতাছি", "কী": "কী"},
    "bn-ctg": {"কী": "কিয়ান", "আছেন": "আছুন", "বলুন": "কউন", "দেখুন": "দেহুন"},
    "bn-syl": {"কী": "কিতা", "আছেন": "আছইন", "বলুন": "কইন", "যাব": "যাইমু"},
    "bn-regional": {"করুন": "করেন", "বলুন": "কন", "দেখুন": "দেখেন"},
}


def dialectize(text: str, dialect: str, *, seed: str = "") -> str:
    """Deterministically apply whole-token dialect substitutions (``seed`` kept for API stability)."""
    table = DIALECTS.get(dialect)
    if table is None:
        raise KeyError(f"unknown dialect {dialect!r}; known: {sorted(DIALECTS)}")
    return " ".join(table.get(tok, tok) for tok in text.split(" "))


@dataclass(frozen=True)
class AcousticProfile:
    name: str
    snr_db: float
    dropout_every: int  # drop a burst every N samples (0 disables)
    dropout_len: int
    echo_delay: int  # samples (0 disables)
    echo_gain: float


ACOUSTIC_PROFILES: dict[str, AcousticProfile] = {
    "street-rickshaw": AcousticProfile("street-rickshaw", 8.0, 0, 0, 0, 0.0),
    "heavy-traffic": AcousticProfile("heavy-traffic", 5.0, 0, 0, 0, 0.0),
    "gsm-dropout": AcousticProfile("gsm-dropout", 16.0, 160, 12, 0, 0.0),
    "speakerphone-echo": AcousticProfile("speakerphone-echo", 18.0, 0, 0, 64, 0.35),
}


def apply_acoustic_profile(samples: list[int], profile: AcousticProfile, *, seed: str = "c12") -> list[int]:
    """Additive noise at ``snr_db`` + GSM-style dropout bursts + delayed echo, over 16-bit PCM."""
    if not samples:
        return []
    rng = random.Random(int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big"))
    rms = math.sqrt(sum(s * s for s in samples) / len(samples)) or 100.0
    std = rms / (10.0 ** (profile.snr_db / 20.0))
    out: list[int] = []
    for i, s in enumerate(samples):
        v = float(s)
        if profile.echo_delay and i >= profile.echo_delay:
            v += profile.echo_gain * samples[i - profile.echo_delay]
        v += rng.gauss(0.0, std)
        if profile.dropout_every and (i % profile.dropout_every) < profile.dropout_len and i >= profile.dropout_every:
            v = 0.0
        out.append(max(-32767, min(32767, int(v))))
    return out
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
