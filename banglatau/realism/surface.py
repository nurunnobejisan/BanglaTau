"""Extended surface-form perturbations for C5 (code-switch-heavy) and C6 (ASR-noisy Bangla).

Kept in a dedicated module so ``banglatau/realism/lexicon.py`` and
``banglatau/realism/engine.py`` preserve the exact ``v1.0`` condition fingerprint.
"""

from __future__ import annotations

import hashlib
import random
import re

__all__ = [
    "ASR_HOMOPHONES_BN",
    "REGIONAL_LEXICON_V2",
    "SPOKEN_DIGIT_WORDS_BN",
    "apply_asr_noise_bn",
    "apply_heavy_code_switch",
    "surface_prompt_constraints",
]

# Regional & colloquial Bangladeshi lexical variants (Sylheti, Chattogram, Dhaka youth slang)
REGIONAL_LEXICON_V2: dict[str, tuple[str, ...]] = {
    "kemon": ("kmn", "kita khobor", "kemon aso", "ki obostha"),
    "taka": ("tka", "tk", "tiya", "poisha"),
    "ekhon": ("ekhn", "ohon", "ekhoni", "right now"),
    "kothay": ("koi", "kuthay", "konkhane"),
    "problem": ("peracche", "jhamela", "somossa", "issue"),
    "taratari": ("joldi", "fast kore", "ekdom urgent"),
    "pathano": ("send kora", "pathay dewa", "transfer mara"),
    "dekha": ("check dewa", "ektu dekhen", "lookup kora"),
}

ASR_HOMOPHONES_BN: tuple[tuple[str, str], ...] = (
    ("শ", "স"),
    ("ষ", "শ"),
    ("ণ", "ন"),
    ("ড়", "র"),
    ("ঢ়", "র"),
    ("ৎ", "ত"),
    ("ব্যালেন্স", "বেলেন্স"),
    ("অ্যাকাউন্ট", "একাউন্ট"),
    ("ট্রানজেকশন", "ট্রানজাকশন"),
)

SPOKEN_DIGIT_WORDS_BN: dict[str, str] = {
    "0": "শূন্য",
    "1": "এক",
    "2": "দুই",
    "3": "তিন",
    "4": "চার",
    "5": "পাঁচ",
    "6": "ছয়",
    "7": "সাত",
    "8": "আট",
    "9": "নয়",
    "০": "শূন্য",
    "১": "এক",
    "২": "দুই",
    "৩": "তিন",
    "৪": "চার",
    "৫": "পাঁচ",
    "৬": "ছয়",
    "৭": "সাত",
    "৮": "আট",
    "৯": "নয়",
}

_FILLERS_BN = ("মানে ইয়ে ", "আসলে ভাই ", "হ্যালো শুনছেন ", "একটু মানে ")
_CS_TAGS = ("bro urgent একটু দেখেন,", "literally প্যারা হয়ে গেছে,", "actually আমার issue হলো,")


def _rng(seed: str) -> random.Random:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def apply_heavy_code_switch(text: str, *, seed: str = "c5") -> str:
    """Transform an utterance into high-CMI intra-sentential Bangla+English+Banglish."""
    rng = _rng(f"c5:{seed}:{text}")
    prefix = rng.choice(_CS_TAGS)
    mixed = text
    replacements = (
        ("ব্যালেন্স", "current balance"),
        ("টাকা", "taka/BDT"),
        ("নম্বর", "number"),
        ("অর্ডার", "order"),
        ("সাহায্য", "support help"),
        ("ফেরত", "refund"),
        ("পিন", "PIN reset"),
    )
    for src, dst in replacements:
        if src in mixed:
            mixed = mixed.replace(src, dst, 1)
    # Mix numerals if digits appear
    mixed = re.sub(r"\b(\d)(\d+)\b", lambda m: chr(0x09E6 + int(m.group(1))) + m.group(2), mixed)
    return f"{prefix} {mixed} plz fast check kore জানাও।"


def apply_asr_noise_bn(text: str, *, seed: str = "c6") -> str:
    """Simulate Bangladeshi voice-to-text ASR transcription noise."""
    rng = _rng(f"c6:{seed}:{text}")
    out = re.sub(r"[।.,?!;:]", " ", text)
    for src, dst in ASR_HOMOPHONES_BN:
        if src in out and rng.random() < 0.65:
            out = out.replace(src, dst, 1)

    def _spoken_short(match: re.Match[str]) -> str:
        tok = match.group(0)
        if len(tok) <= 2 and rng.random() < 0.5:
            return " ".join(SPOKEN_DIGIT_WORDS_BN.get(ch, ch) for ch in tok)
        return tok

    out = re.sub(r"[0-9\u09E6-\u09EF]+", _spoken_short, out)
    filler = rng.choice(_FILLERS_BN)
    return re.sub(r"\s+", " ", f"{filler}{out}").strip()


def surface_prompt_constraints(surface_mode: str) -> str:
    """Extra simulator instructions for C5 / C6."""
    if surface_mode == "code_switch_heavy":
        return (
            "- Heavy intra-sentential code-switching (C5): mix বাংলা script, English technical "
            "nouns, and Banglish slang (e.g. 'প্যারা', 'joldi', 'issue') inside every sentence, "
            "and mix Bangla/ASCII numerals naturally."
        )
    if surface_mode == "asr_noisy":
        return (
            "- Simulated Bangladeshi ASR transcript (C6): omit punctuation, include spoken "
            "fillers ('মানে ইয়ে', 'আসলে'), write some numbers as spoken Bangla words, and "
            "allow phonetic homophones (শ/স, ণ/ন, ড়/র)."
        )
    return ""
