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
from typing import TypedDict

__all__ = [
    "ACOUSTIC_PROFILES",
    "DIALECTS",
    "DIALECT_LEXICON",
    "DIALECT_PROFILES",
    "AcousticProfile",
    "apply_acoustic_profile",
    "apply_dialect",
    "detect_dialect_markers",
    "dialectize",
    "dialectize_sentence",
    "register_fidelity",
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
    "chittagonian": {"kemon": "ken", "taka": "tiya", "ache": "ase", "koto": "hoto", "bhai": "bai", "amar": "ar", "korte": "gorte", "chai": "sai", "hobe": "oibo"},
    "sylheti": {"kemon": "kila", "taka": "teka", "ache": "ase", "koto": "koto", "bhai": "bai", "amar": "amar", "korte": "kortam", "chai": "sai", "hobe": "oibo"},
    "noakhali": {"kemon": "kemon", "taka": "tega", "ache": "ase", "koto": "hoto", "bhai": "bai", "amar": "aar", "korte": "kortam", "chai": "sai", "hobe": "oibo"},
    "barishal": {"kemon": "kemon", "taka": "taha", "ache": "ase", "koto": "koto", "bhai": "bhai", "amar": "mor", "korte": "koirte", "chai": "chai", "hobe": "hoibo"},
    "rajshahi": {"kemon": "kemon", "taka": "taka", "ache": "ache", "koto": "koto", "bhai": "bhai", "amar": "hamar", "korte": "kortey", "chai": "chai", "hobe": "hobe"},
    "rangpuri": {"kemon": "kemne", "taka": "taka", "ache": "ase", "koto": "koto", "bhai": "bhai", "amar": "mor", "korte": "korbar", "chai": "chai", "hobe": "hobe"},
}


class DialectProfile(TypedDict):
    """Shape of one :data:`DIALECT_PROFILES` entry (region label, markers, register)."""

    region: str
    markers: list[str]
    register: str


DIALECT_PROFILES: dict[str, DialectProfile] = {
    "chittagonian": {"region": "Chattogram", "markers": ["ken", "tiya", "gorte", "oibo"], "register": "informal"},
    "sylheti": {"region": "Sylhet", "markers": ["kila", "teka", "kortam", "oibo"], "register": "informal"},
    "noakhali": {"region": "Noakhali", "markers": ["tega", "hoto", "aar", "oibo"], "register": "informal"},
    "barishal": {"region": "Barishal", "markers": ["taha", "mor", "koirte", "hoibo"], "register": "mixed"},
    "rajshahi": {"region": "Rajshahi", "markers": ["hamar", "kortey", "ache"], "register": "mixed"},
    "rangpuri": {"region": "Rangpur", "markers": ["kemne", "mor", "korbar", "ase"], "register": "mixed"},
}


def apply_dialect(text: str, dialect: str) -> str:
    """Apply regional Banglish lexical substitutions for a supported dialect."""
    mapping = DIALECT_LEXICON.get(dialect.lower())
    if not mapping:
        raise ValueError(f"Unsupported dialect '{dialect}'. Choose from: {sorted(DIALECT_LEXICON)}")
    words = text.split()
    return " ".join(mapping.get(w.lower(), w) for w in words)


def dialectize_sentence(text: str, dialect: str) -> str:
    """Sentence-level dialect rewrite (token substitution; preserves punctuation spacing)."""
    mapping = DIALECT_LEXICON.get(dialect.lower())
    if not mapping:
        raise ValueError(f"Unsupported dialect '{dialect}'. Choose from: {sorted(DIALECT_LEXICON)}")
    out: list[str] = []
    for tok in text.split():
        prefix = ""
        suffix = ""
        core = tok
        while core and not core[0].isalnum():
            prefix += core[0]
            core = core[1:]
        while core and not core[-1].isalnum():
            suffix = core[-1] + suffix
            core = core[:-1]
        repl = mapping.get(core.lower(), core)
        out.append(prefix + repl + suffix)
    return " ".join(out)


def detect_dialect_markers(text: str) -> dict[str, int]:
    """Count dialect marker hits per dialect (simple register-fidelity signal)."""
    lower = {t.strip(".,!?\"'").lower() for t in text.split()}
    scores: dict[str, int] = {}
    for name, profile in DIALECT_PROFILES.items():
        markers = [marker.lower() for marker in profile["markers"]]
        scores[name] = sum(1 for m in markers if m in lower)
    return scores


def register_fidelity(text: str, dialect: str) -> dict[str, object]:
    """Return a simple register-fidelity score for text against a target dialect."""
    name = dialect.lower()
    if name not in DIALECT_PROFILES:
        raise ValueError(f"Unsupported dialect '{dialect}'. Choose from: {sorted(DIALECT_PROFILES)}")
    scores = detect_dialect_markers(text)
    target = scores.get(name, 0)
    best = max(scores.values()) if scores else 0
    other = max((v for k, v in scores.items() if k != name), default=0)
    fidelity = 0.0 if best == 0 else round(target / best, 4)
    return {"dialect": name, "target_markers": target, "other_max_markers": other, "fidelity": fidelity, "matched": target > 0 and target >= other, "register": DIALECT_PROFILES[name]["register"]}
