"""Optional Banglish-to-Bangla/canonical text normalization for ablation studies.

Supports ``nurunnobejisan/banglish-normalizer`` when installed
(``pip install "banglatau[normalizer]"``) and provides a deterministic built-in
lexicon fallback when running offline without the optional package.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from banglatau.realism.lexicon import LEXICON

__all__ = [
    "is_banglish_normalizer_installed",
    "normalize_banglish_text",
    "normalizer_backend",
]


@lru_cache(maxsize=1)
def _load_external_normalizer() -> Any | None:
    try:
        import banglish_normalizer

        if hasattr(banglish_normalizer, "normalize"):
            return banglish_normalizer.normalize
        if hasattr(banglish_normalizer, "BanglishNormalizer"):
            inst = banglish_normalizer.BanglishNormalizer()
            if hasattr(inst, "normalize"):
                return inst.normalize
    except Exception:
        return None
    return None


@lru_cache(maxsize=1)
def _variant_to_canonical() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for canonical, variants in LEXICON.items():
        for variant in variants:
            mapping.setdefault(variant.lower(), canonical)
    # Common high-frequency Banglish abbreviations & typos
    mapping.update(
        {
            "tk": "taka",
            "tka": "taka",
            "bt": "but",
            "msg": "message",
            "msgs": "messages",
            "plz": "please",
            "pls": "please",
            "aseni": "asheni",
            "ashni": "asheni",
            "kaita": "kete",
            "nise": "niyeche",
            "niche": "niyeche",
            "koto": "koto",
            "vule": "bhule",
            "vul": "bhul",
        }
    )
    return mapping


def is_banglish_normalizer_installed() -> bool:
    """Return True if the external ``banglish_normalizer`` package is importable."""
    return _load_external_normalizer() is not None


def normalizer_backend() -> str:
    """Return the active normalizer backend name."""
    return "banglish-normalizer" if is_banglish_normalizer_installed() else "builtin-fallback"


def normalize_banglish_text(text: str) -> str:
    """Normalize noisy Banglish text while preserving numbers, IDs, and Bangla script."""
    if not text or not text.strip():
        return text
    ext = _load_external_normalizer()
    if ext is not None:
        try:
            res = ext(text)
            if isinstance(res, str) and res.strip():
                return res
        except Exception:
            pass

    vocab = _variant_to_canonical()
    tokens = re.split(r"(\s+)", text.strip())
    out: list[str] = []
    for tok in tokens:
        if not tok or tok.isspace():
            out.append(tok)
            continue
        m = re.match(r"^([^\w]*)(.*?)([^\w]*)$", tok)
        if not m:
            out.append(tok)
            continue
        lead, core, trail = m.groups()
        canon = vocab.get(core.lower())
        out.append(f"{lead}{canon if canon is not None else core}{trail}")
    return re.sub(r"\s{2,}", " ", "".join(out)).strip()
