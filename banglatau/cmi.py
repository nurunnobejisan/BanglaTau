"""Word/token-level Code-Mixing Index (CMI) for BanglaTau.

Implements Gambäck & Das (2014) CMI over word/token tags ``bn``, ``en``,
``univ``, and ``unk``:

    CMI = 100 * (1 - max(n_bn, n_en) / (n - u))   if n > u else 0

where ``u = n_universal + n_unknown``.  No tokenizer subwords are used.
All thresholds and extra wordlists live in ``configs/cmi.yaml``.
"""

from __future__ import annotations

import hashlib
import itertools
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from banglatau.paths import configs_dir
from banglatau.realism.lexicon import LEXICON
from banglatau.schema import CMIStats

__all__ = [
    "CMIConfig",
    "Tag",
    "TaggedToken",
    "compute_cmi",
    "load_cmi_config",
    "tag_tokens",
    "tokenize",
]

Tag = Literal["bn", "en", "univ", "unk"]

_DATA_DIR = Path(__file__).resolve().parent / "data"
_EN_WORDLIST_PATH = _DATA_DIR / "en_wordlist.txt"

# Tokenization patterns (ordered by precedence).
# - URLs and emails are kept intact.
# - Phone numbers (BD 01XXXXXXXXX or +8801XXXXXXXXX in ASCII or Bangla digits).
# - Currency amounts: "৳৫০০", "৳500", "$20", "500tk", "500টাকা".
# - Numbers (ASCII or Bangla digits, with optional , or . grouping).
# - Bengali script runs (excluding danda ।/॥, Bengali digits, and taka sign ৳/৲).
#   Keeps hasanta (্), ZWJ/ZWNJ, and Bengali combining marks inside the token.
# - Latin script runs (splits at script boundaries, e.g. "bKash-এ" -> "bKash", "এ").
_TOKEN_RE = re.compile(
    r"""
    https?://[^\s]+
    | www\.[^\s]+
    | [A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}
    | (?:\+?88)?01[3-9]\d{8}
    | (?:\+?৮৮)?০১[৩-৯][০-৯]{8}
    | [৳$€£₹][0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*
    | [0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*(?:[Tt][Kk]|[Tt]aka|টাকা|%)
    | [0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*
    | [\u0980-\u09E5\u09F0\u09F1\u09F4-\u09FF\u200C\u200D]+
    | [A-Za-z]+
    | [৳$€£₹]
    """,
    re.VERBOSE,
)

_BANGLA_LETTER_RE = re.compile(r"[\u0980-\u09E5\u09F0\u09F1\u09F4-\u09FF]")
_URL_RE = re.compile(r"^(?:https?://|www\.)", re.IGNORECASE)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_AMOUNT_RE = re.compile(
    r"^(?:[৳$€£₹][0-9\u09E6-\u09EF.,]+|[0-9\u09E6-\u09EF.,]+(?:tk|taka|টাকা|%))$",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"^[0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*$")
_LATIN_WORD_RE = re.compile(r"^[A-Za-z]+$")


@dataclass(frozen=True)
class TaggedToken:
    """A single token and its resolved language tag."""

    token: str
    tag: Tag


@dataclass(frozen=True)
class CMIConfig:
    """Typed configuration loaded from ``configs/cmi.yaml``."""

    tagger_version: str
    neighbour_window: int
    unk_warn_threshold: float
    default_field: str
    entities: frozenset[str]
    extra_bn_words: frozenset[str]
    extra_en_words: frozenset[str]


def _parse_simple_yaml(text: str) -> dict[str, object]:
    """Minimal deterministic YAML parser for ``configs/cmi.yaml`` (no runtime deps)."""
    data: dict[str, object] = {}
    current_list_key: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("- ") and current_list_key is not None:
            item = line[2:].strip().strip("\"'")
            lst = data[current_list_key]
            assert isinstance(lst, list)
            lst.append(item)
            continue
        current_list_key = None
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        key = key.strip()
        val = rest.strip()
        if not val:
            data[key] = []
            current_list_key = key
        elif val.startswith("[") and val.endswith("]"):
            items = [x.strip().strip("\"'") for x in val[1:-1].split(",") if x.strip()]
            data[key] = items
        else:
            unquoted = val.strip("\"'")
            if unquoted.isdigit():
                data[key] = int(unquoted)
            else:
                try:
                    data[key] = float(unquoted) if "." in unquoted and val[0] not in "\"'" else unquoted
                except ValueError:
                    data[key] = unquoted
    return data


@lru_cache(maxsize=1)
def load_cmi_config(path: Path | None = None) -> CMIConfig:
    """Load and cache ``configs/cmi.yaml``."""
    cfg_path = path or (configs_dir() / "cmi.yaml")
    raw = _parse_simple_yaml(cfg_path.read_text(encoding="utf-8"))
    entities_raw = raw.get("entities")
    extra_bn_raw = raw.get("extra_bn_words")
    extra_en_raw = raw.get("extra_en_words")
    return CMIConfig(
        tagger_version=str(raw["tagger_version"]),
        neighbour_window=int(str(raw["neighbour_window"])),
        unk_warn_threshold=float(str(raw["unk_warn_threshold"])),
        default_field=str(raw["default_field"]),
        entities=frozenset(str(x).lower() for x in (entities_raw if isinstance(entities_raw, list) else [])),
        extra_bn_words=frozenset(str(x).lower() for x in (extra_bn_raw if isinstance(extra_bn_raw, list) else [])),
        extra_en_words=frozenset(str(x).lower() for x in (extra_en_raw if isinstance(extra_en_raw, list) else [])),
    )


@dataclass(frozen=True)
class _Lexicons:
    bn_words: frozenset[str]
    en_words: frozenset[str]
    lexicon_sha: str


@lru_cache(maxsize=1)
def _load_lexicons() -> _Lexicons:
    """Load and cache Banglish + English wordlists and compute a 12-hex SHA."""
    cfg = load_cmi_config()
    bn: set[str] = set(cfg.extra_bn_words)
    for base, variants in LEXICON.items():
        for phrase in (base, *variants):
            for part in phrase.lower().split():
                if _LATIN_WORD_RE.match(part):
                    bn.add(part)

    en: set[str] = set(cfg.extra_en_words)
    for line in _EN_WORDLIST_PATH.read_text(encoding="utf-8").splitlines():
        word = line.strip().lower()
        if word and not word.startswith("#"):
            en.add(word)

    h = hashlib.sha256()
    for w in sorted(bn):
        h.update(b"bn:")
        h.update(w.encode("utf-8"))
        h.update(b"\n")
    for w in sorted(en):
        h.update(b"en:")
        h.update(w.encode("utf-8"))
        h.update(b"\n")
    for w in sorted(cfg.entities):
        h.update(b"ent:")
        h.update(w.encode("utf-8"))
        h.update(b"\n")

    return _Lexicons(
        bn_words=frozenset(bn),
        en_words=frozenset(en),
        lexicon_sha=h.hexdigest()[:12],
    )


def _collapse_elongation_candidates(word: str) -> tuple[str, ...]:
    """Return exact, 2-char-collapsed, and 1-char-collapsed lowercase forms."""
    w = word.lower()
    c2 = re.sub(r"(.)\1{2,}", r"\1\1", w)
    c1 = re.sub(r"(.)\1{2,}", r"\1", w)
    seen: list[str] = []
    for cand in (w, c2, c1):
        if cand not in seen:
            seen.append(cand)
    return tuple(seen)


def tokenize(text: str) -> list[str]:
    """NFC-normalise and tokenize ``text`` at whitespace, punctuation and script boundaries."""
    if not text:
        return []
    norm = unicodedata.normalize("NFC", text)
    return _TOKEN_RE.findall(norm)


def _classify_token(tok: str, cfg: CMIConfig, lex: _Lexicons) -> Literal["bn", "en", "univ", "unk", "ambig"]:
    if _BANGLA_LETTER_RE.search(tok):
        return "bn"
    if (
        _URL_RE.match(tok)
        or _EMAIL_RE.match(tok)
        or _AMOUNT_RE.match(tok)
        or _NUMBER_RE.match(tok)
        or not _LATIN_WORD_RE.match(tok)
    ):
        return "univ"

    lowered = tok.lower()
    if lowered in cfg.entities:
        return "univ"

    for cand in _collapse_elongation_candidates(lowered):
        in_bn = cand in lex.bn_words
        in_en = cand in lex.en_words
        if in_bn and in_en:
            return "ambig"
        if in_bn:
            return "bn"
        if in_en:
            return "en"
    return "unk"


def _tag_tokens_internal(tokens: list[str]) -> tuple[list[TaggedToken], int]:
    cfg = load_cmi_config()
    lex = _load_lexicons()

    raw_tags = [_classify_token(tok, cfg, lex) for tok in tokens]
    n_ambiguous = sum(1 for t in raw_tags if t == "ambig")

    unambig_counts = Counter(t for t in raw_tags if t in {"bn", "en"})
    utterance_dominant: Literal["bn", "en"] = (
        "bn" if unambig_counts["bn"] > unambig_counts["en"] else "en"
    )

    resolved: list[TaggedToken] = []
    window = cfg.neighbour_window
    for idx, (tok, tag) in enumerate(zip(tokens, raw_tags, strict=True)):
        if tag != "ambig":
            resolved.append(TaggedToken(token=tok, tag=tag))
            continue

        left = max(0, idx - window)
        right = min(len(tokens), idx + window + 1)
        nb_counts: Counter[str] = Counter()
        for j in range(left, right):
            if j == idx:
                continue
            nb_tag = raw_tags[j]
            if nb_tag in {"bn", "en"}:
                nb_counts[nb_tag] += 1

        bn_nb = nb_counts["bn"]
        en_nb = nb_counts["en"]
        if bn_nb > en_nb:
            final_tag: Tag = "bn"
        elif en_nb > bn_nb:
            final_tag = "en"
        else:
            final_tag = utterance_dominant
        resolved.append(TaggedToken(token=tok, tag=final_tag))

    return resolved, n_ambiguous


def tag_tokens(tokens: list[str]) -> list[TaggedToken]:
    """Tag each token as ``bn``, ``en``, ``univ``, or ``unk`` (deterministic)."""
    tagged, _ = _tag_tokens_internal(tokens)
    return tagged


def compute_cmi(text: str, *, field: str | None = None) -> CMIStats:
    """Compute Gambäck & Das (2014) CMI and token counts for ``text``."""
    cfg = load_cmi_config()
    lex = _load_lexicons()

    tokens = tokenize(text)
    tagged, n_ambiguous = _tag_tokens_internal(tokens)

    n = len(tagged)
    n_bn = sum(1 for t in tagged if t.tag == "bn")
    n_en = sum(1 for t in tagged if t.tag == "en")
    n_univ = sum(1 for t in tagged if t.tag == "univ")
    n_unk = sum(1 for t in tagged if t.tag == "unk")
    u = n_univ + n_unk

    cmi = round(100.0 * (1.0 - max(n_bn, n_en) / (n - u)), 2) if n > u else 0.0
    assert 0.0 <= cmi <= 50.0, f"2-language CMI must be in [0, 50], got {cmi}"

    lang_seq = [t.tag for t in tagged if t.tag in {"bn", "en"}]
    switch_points = sum(1 for a, b in itertools.pairwise(lang_seq) if a != b)

    if n_bn > n_en:
        dominant: Literal["bn", "en", "none"] = "bn"
    elif n_en > n_bn:
        dominant = "en"
    else:
        dominant = "none"

    return CMIStats(
        cmi=cmi,
        switch_points=switch_points,
        n_tokens=n,
        n_bn=n_bn,
        n_en=n_en,
        n_universal=n_univ,
        n_unknown=n_unk,
        n_ambiguous=n_ambiguous,
        dominant=dominant,
        field=field or cfg.default_field,
        tagger_version=cfg.tagger_version,
        lexicon_sha=lex.lexicon_sha,
    )
