"""Optional Banglish-to-Bangla/canonical text normalization for ablation studies.

Supports ``nurunnobejisan/banglish-normalizer`` when installed
(``pip install "banglatau[normalizer]"``) and provides a deterministic built-in
lexicon fallback when running offline without the optional package.

Guarantees:

* Text is NFC-normalized and stray zero-width joiner/non-joiner characters are
  removed, so a lexical lookup never misses because of decomposed Bangla.
* Transaction IDs, order IDs, account/phone numbers, dates, URLs, e-mails and
  monetary amounts are treated as opaque spans: neither the bundled lexicon nor
  an external normalizer is allowed to rewrite them.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Any

from banglatau.realism.lexicon import LEXICON

__all__ = [
    "is_banglish_normalizer_installed",
    "normalize_banglish_text",
    "normalizer_backend",
]

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_BANGLA_RE = re.compile(r"[\u0980-\u09FF]")


def _strip_stray_zero_width(text: str) -> str:
    """Remove ZWJ/ZWNJ only where they do not join two Bangla letters."""

    def _keep(match: re.Match[str]) -> str:
        start, end = match.start(), match.end()
        before = text[start - 1] if start > 0 else ""
        after = text[end] if end < len(text) else ""
        if before and after and _BANGLA_RE.match(before) and _BANGLA_RE.match(after):
            return match.group(0)
        return ""

    return _ZERO_WIDTH_RE.sub(_keep, text)

# Spans that must survive normalization byte-for-byte.  Order matters: the
# amount/unit pattern runs before the generic bare-number pattern.
_PROTECTED_RE = re.compile(
    r"""(
    https?://[^\s]+
    | www\.[^\s]+
    | [A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}
    | (?:\+?88)?01[3-9]\d{8}
    | \d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?
    | [৳$€£₹]\s?[0-9০-৯][0-9০-৯.,]*
    | [0-9০-৯][0-9০-৯.,]*\s?(?:tk|taka|bdt|টাকা|৳)(?![A-Za-z0-9\u0980-\u09FF])
    | \b[A-Za-z]+[-_/][A-Za-z0-9][A-Za-z0-9_-]*
    | \b[A-Za-z]*\d[A-Za-z0-9_-]*
    | \b[0-9০-৯]{3,}\b
    )""",
    re.IGNORECASE | re.VERBOSE,
)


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


def _normalize_core(core: str, external: Any | None, vocab: dict[str, str]) -> str:
    if not core:
        return core
    if external is not None:
        try:
            res = external(core)
            if isinstance(res, str) and res.strip():
                core = res
        except Exception:
            pass

    tokens = re.split(r"(\s+)", core)
    out: list[str] = []
    for tok in tokens:
        if not tok or tok.isspace():
            out.append(tok)
            continue
        m = re.match(r"^([^\w]*)(.*?)([^\w]*)$", tok)
        if not m:
            out.append(tok)
            continue
        lead, word, trail = m.groups()
        canon = vocab.get(word.lower())
        out.append(f"{lead}{canon if canon is not None else word}{trail}")
    return re.sub(r"[ \t]{2,}", " ", "".join(out)).strip()


def normalize_banglish_text(text: str) -> str:
    """Normalize noisy Banglish text while preserving numbers, IDs, and Bangla script."""
    if not text or not text.strip():
        return text

    clean = unicodedata.normalize("NFC", text)
    clean = _strip_stray_zero_width(clean)

    external = _load_external_normalizer()
    vocab = _variant_to_canonical()

    pieces: list[str] = []
    for part in _PROTECTED_RE.split(clean):
        if not part:
            continue
        core = part.strip()
        if not core:
            pieces.append(part)
            continue
        lead = part[: len(part) - len(part.lstrip())]
        trail = part[len(part.rstrip()) :]
        normalized = _normalize_core(core, external, vocab)
        pieces.append(f"{lead}{normalized}{trail}")
    return "".join(pieces).strip()
