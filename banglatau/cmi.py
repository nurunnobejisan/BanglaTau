"""Word/token-level Code-Mixing Index (CMI) for BanglaTau.

Implements Gambäck & Das (2014) CMI over word/token tags ``bn``, ``en``,
``ne``, ``univ``, and ``unk``:

    CMI = 100 * (1 - max(n_bn, n_en) / (n - u))   if n > u else 0

where ``u = n_ne + n_universal + n_unknown``.  No tokenizer subwords are used.

Tagging & Loanword Policy
-------------------------
* **Script-aware loanwords:** In a Bengali-script matrix (utterance contains
  Bengali-script tokens), Latin-script English tokens (e.g. ``আমার order টা``)
  are script switches and are tagged ``en``.
* **Matrix language resolution:** In a Latin-script matrix (English or
  Banglish), ambiguous tokens (present in both the Banglish lexicon and
  Tier-1 common English) are resolved to the utterance's **matrix language**
  (majority of unambiguous ``bn`` vs ``en`` tokens; ties break to ``en``).
* **Two-tier English lexicon:** Tier 1 (``en_common.txt`` + ``extra_en_words``)
  determines English/ambiguous status; Tier 2 (``en_wordlist.txt`` / web2) is
  used only as an ``unk`` fallback and never outvotes ``LEXICON``.
* **Bengali-script loanwords:** English loanwords written in Bengali script
  (e.g. ``অ্যাকাউন্ট``) are tagged ``bn``.
* **Named entities (``ne``) and universal tokens (``univ``):** Excluded from
  ``n - u``; IDs, codes, amounts, numbers, ordinals, URLs, emails, phone
  numbers, punctuation, and emoji are ``univ``.
"""

from __future__ import annotations

import hashlib
import importlib.resources as pkg_resources
import itertools
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field

from banglatau.paths import domains_dir
from banglatau.realism.lexicon import LEXICON

__all__ = [
    "CMIConfig",
    "CMIStats",
    "Tag",
    "TaggedToken",
    "compute_cmi",
    "load_cmi_config",
    "tag_tokens",
    "tokenize",
]

Tag = Literal["bn", "en", "ne", "univ", "unk"]

_GENERIC_BRAND_WORDS = frozenset(
    {"bank", "pay", "telecom", "plc", "ltd", "house", "corner", "store", "foods", "line"}
)

# Tokenization patterns (ordered by precedence).
# Pre-tokenization matches IDs, codes, dates, phone numbers, URLs, emails, and
# amounts BEFORE splitting on hyphens or script boundaries so codes like
# "TXN-9008", "LN-3001", "O1004", "৳15000", "500tk", "1st" stay intact.
_TOKEN_RE = re.compile(
    r"""
    https?://[^\s]+
    | www\.[^\s]+
    | [A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}
    | \d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2})?
    | \d{1,2}:\d{2}(?::\d{2})?
    | (?:\+?88)?01[3-9]\d{8}
    | (?:\+?৮৮)?০১[৩-৯][০-৯]{8}
    | (?:[A-Za-z]+-)+[A-Za-z0-9-]*\d[A-Za-z0-9-]*
    | [A-Za-z]+\d+[A-Za-z0-9]*
    | [৳$€£₹][0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*
    | [0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*(?:[Tt][Kk]|[Tt]aka|টাকা|[A-Za-z]+|%)
    | [0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*
    | [\u0980-\u09E5\u09F0\u09F1\u09F4-\u09FF\u200C\u200D]+
    | [A-Za-z]+(?:['’][A-Za-z]+)?
    | [৳$€£₹]
    """,
    re.VERBOSE,
)

_BANGLA_LETTER_RE = re.compile(r"[\u0980-\u09E5\u09F0\u09F1\u09F4-\u09FF]")
_URL_RE = re.compile(r"^(?:https?://|www\.)", re.IGNORECASE)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_CODE_OR_ID_RE = re.compile(
    r"^(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2})?|\d{1,2}:\d{2}(?::\d{2})?|(?:[A-Za-z]+-)+[A-Za-z0-9-]*\d[A-Za-z0-9-]*|[A-Za-z]+\d+[A-Za-z0-9]*|[0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*[A-Za-z]+)$"
)
_AMOUNT_RE = re.compile(
    r"^(?:[৳$€£₹][0-9\u09E6-\u09EF.,]+"
    r"|[0-9\u09E6-\u09EF.,]+(?:tk|taka|bdt|টাকা|৳|%))$",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"^[0-9\u09E6-\u09EF]+(?:[.,][0-9\u09E6-\u09EF]+)*$")
_LATIN_WORD_RE = re.compile(r"^[A-Za-z]+(?:'[A-Za-z]+)?$")
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_CURRENCY_WORDS = frozenset({"bdt", "tk", "৳"})


def _strip_stray_zero_width(text: str) -> str:
    """Remove ZWJ/ZWNJ only when they are not joining two Bangla letters."""

    def _keep(match: re.Match[str]) -> str:
        start, end = match.start(), match.end()
        before = text[start - 1] if start > 0 else ""
        after = text[end] if end < len(text) else ""
        if before and after and _BANGLA_LETTER_RE.match(before) and _BANGLA_LETTER_RE.match(after):
            return match.group(0)
        return ""

    return _ZERO_WIDTH_RE.sub(_keep, text)


_EN_CONTRACTIONS = frozenset(
    {
        "don't",
        "doesn't",
        "didn't",
        "can't",
        "won't",
        "wouldn't",
        "shouldn't",
        "couldn't",
        "isn't",
        "aren't",
        "wasn't",
        "weren't",
        "haven't",
        "hasn't",
        "hadn't",
        "i'm",
        "you're",
        "we're",
        "they're",
        "it's",
        "that's",
        "what's",
        "who's",
        "i'll",
        "you'll",
        "we'll",
        "they'll",
        "i've",
        "you've",
        "we've",
        "they've",
        "i'd",
        "you'd",
        "let's",
    }
)


class CMIStats(BaseModel):
    """Token-level Code-Mixing Index (Gambäck & Das, 2014) statistics."""

    cmi: float = Field(ge=0.0, le=100.0)
    switch_points: int = Field(ge=0)
    n_tokens: int = Field(ge=0)
    n_bn: int = Field(ge=0)
    n_en: int = Field(ge=0)
    n_ne: int = Field(ge=0)
    n_universal: int = Field(ge=0)
    n_unknown: int = Field(ge=0)
    n_ambiguous: int = Field(ge=0)
    dominant: Literal["bn", "en", "none"]
    field: str
    tagger_version: str
    lexicon_sha: str
    model_config = {"extra": "forbid"}


@dataclass(frozen=True)
class TaggedToken:
    """A single token and its resolved language tag."""

    token: str
    tag: Tag


@dataclass(frozen=True)
class CMIConfig:
    """Typed configuration loaded from ``banglatau/data/cmi.json``."""

    tagger_version: str
    unk_warn_threshold: float
    default_field: str
    entities: frozenset[str]
    extra_bn_words: frozenset[str]
    extra_en_words: frozenset[str]


@lru_cache(maxsize=1)
def load_cmi_config() -> CMIConfig:
    """Load and cache ``banglatau/data/cmi.json`` via ``importlib.resources``."""
    raw = json.loads(
        pkg_resources.files("banglatau.data").joinpath("cmi.json").read_text(encoding="utf-8")
    )
    return CMIConfig(
        tagger_version=str(raw["tagger_version"]),
        unk_warn_threshold=float(raw["unk_warn_threshold"]),
        default_field=str(raw["default_field"]),
        entities=frozenset(str(x).lower() for x in raw.get("entities", [])),
        extra_bn_words=frozenset(str(x).lower() for x in raw.get("extra_bn_words", [])),
        extra_en_words=frozenset(str(x).lower() for x in raw.get("extra_en_words", [])),
    )


def _extract_db_entities(en_words: frozenset[str]) -> frozenset[str]:
    """Extract named-entity tokens from domain ``db.json`` files."""
    base = domains_dir()
    if not base.is_dir():
        return frozenset()
    nes: set[str] = set()

    def _add_tokens(text: str, *, skip_en: bool = False) -> None:
        for part in re.findall(r"[A-Za-z]+", text):
            low = part.lower()
            if len(low) < 2:
                continue
            if skip_en and (low in en_words or low in _GENERIC_BRAND_WORDS):
                continue
            nes.add(low)

    for domain_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        db_path = domain_dir / "db.json"
        if not db_path.exists():
            continue
        db = json.loads(db_path.read_text(encoding="utf-8"))
        meta = db.get("meta")
        if isinstance(meta, dict) and isinstance(meta.get("brand"), str):
            _add_tokens(meta["brand"], skip_en=True)
        for key in ("customers", "subscribers", "accounts"):
            for rec in db.get(key, []):
                if isinstance(rec, dict):
                    if isinstance(rec.get("name"), str):
                        _add_tokens(rec["name"])
                    if isinstance(rec.get("district"), str):
                        _add_tokens(rec["district"])
                    if isinstance(rec.get("branch"), str):
                        _add_tokens(rec["branch"])
        for prod in db.get("products", []):
            if isinstance(prod, dict):
                if isinstance(prod.get("name"), str):
                    _add_tokens(prod["name"], skip_en=True)
                if isinstance(prod.get("seller"), str):
                    _add_tokens(prod["seller"], skip_en=True)
    return frozenset(nes)


@dataclass(frozen=True)
class _Lexicons:
    bn_words: frozenset[str]
    en_tier1: frozenset[str]
    en_tier2: frozenset[str]
    ne_words: frozenset[str]
    lexicon_sha: str


@lru_cache(maxsize=1)
def _load_lexicons() -> _Lexicons:
    """Load and cache Banglish, Tier-1/2 English, and NE wordlists."""
    cfg = load_cmi_config()
    bn: set[str] = set(cfg.extra_bn_words)
    for base, variants in LEXICON.items():
        for phrase in (base, *variants):
            for part in phrase.lower().split():
                if re.fullmatch(r"[a-z]+", part):
                    bn.add(part)

    tier1: set[str] = set(cfg.extra_en_words)
    common_text = (
        pkg_resources.files("banglatau.data").joinpath("en_common.txt").read_text(encoding="utf-8")
    )
    for line in common_text.splitlines():
        word = line.strip().lower()
        if word and not word.startswith("#"):
            tier1.add(word)
    tier1_frozen = frozenset(tier1)

    tier2: set[str] = set()
    wordlist_text = (
        pkg_resources.files("banglatau.data")
        .joinpath("en_wordlist.txt")
        .read_text(encoding="utf-8")
    )
    for line in wordlist_text.splitlines():
        word = line.strip().lower()
        if word and not word.startswith("#"):
            tier2.add(word)
    tier2_frozen = frozenset(tier2)

    ne = set(cfg.entities) | set(_extract_db_entities(tier1_frozen | tier2_frozen))

    h = hashlib.sha256()
    for w in sorted(bn):
        h.update(b"bn:")
        h.update(w.encode("utf-8"))
        h.update(b"\n")
    for w in sorted(tier1_frozen):
        h.update(b"t1:")
        h.update(w.encode("utf-8"))
        h.update(b"\n")
    for w in sorted(tier2_frozen):
        h.update(b"t2:")
        h.update(w.encode("utf-8"))
        h.update(b"\n")
    for w in sorted(ne):
        h.update(b"ne:")
        h.update(w.encode("utf-8"))
        h.update(b"\n")

    return _Lexicons(
        bn_words=frozenset(bn),
        en_tier1=tier1_frozen,
        en_tier2=tier2_frozen,
        ne_words=frozenset(ne),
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


def _en_inflection_candidates(word: str) -> tuple[str, ...]:
    """Generate candidate English base lemmas for inflected forms."""
    cands: list[str] = []
    if word.endswith("ies") and len(word) > 4:
        cands.append(word[:-3] + "y")
    if word.endswith("ied") and len(word) > 4:
        cands.append(word[:-3] + "y")
    if word.endswith("ier") and len(word) > 4:
        cands.append(word[:-3] + "y")
    if word.endswith("iest") and len(word) > 5:
        cands.append(word[:-4] + "y")
    if word.endswith("es") and len(word) > 3:
        cands.extend([word[:-2], word[:-1]])
    if word.endswith("s") and len(word) > 2:
        cands.append(word[:-1])
    for suffix in ("ed", "ing", "er", "est"):
        if word.endswith(suffix) and len(word) >= len(suffix) + 2:
            stem = word[: -len(suffix)]
            cands.append(stem)
            cands.append(stem + "e")
            if len(stem) >= 2 and stem[-1] == stem[-2]:
                cands.append(stem[:-1])
    return tuple(cands)


def tokenize(text: str) -> list[str]:
    """NFC-normalise and tokenize ``text`` preserving IDs, codes, amounts, and stems."""
    if not text:
        return []
    norm = unicodedata.normalize("NFC", text).replace("\u2019", "'")
    norm = _strip_stray_zero_width(norm)
    tokens: list[str] = []
    for tok in _TOKEN_RE.findall(norm):
        if tok.lower().endswith("'s") and len(tok) > 2 and _LATIN_WORD_RE.match(tok):
            tokens.append(tok[:-2])
        else:
            tokens.append(tok)
    return tokens


def _classify_token(tok: str, lex: _Lexicons) -> Literal["bn", "en", "ne", "univ", "unk", "ambig"]:
    if _BANGLA_LETTER_RE.search(tok):
        return "bn"
    if tok.lower() in _CURRENCY_WORDS:
        return "univ"
    if (
        _URL_RE.match(tok)
        or _EMAIL_RE.match(tok)
        or _CODE_OR_ID_RE.match(tok)
        or _AMOUNT_RE.match(tok)
        or _NUMBER_RE.match(tok)
        or not _LATIN_WORD_RE.match(tok)
    ):
        return "univ"

    lowered = tok.lower()
    if lowered in lex.ne_words:
        return "ne"
    if lowered in _EN_CONTRACTIONS:
        return "en"

    for cand in _collapse_elongation_candidates(lowered):
        in_bn = cand in lex.bn_words
        in_t1 = cand in lex.en_tier1
        if in_bn and in_t1:
            return "ambig"
        if in_bn:
            return "bn"
        if in_t1:
            return "en"

    for stem in _en_inflection_candidates(lowered):
        if stem in lex.en_tier1:
            return "en"

    # Tier-2 fallback (web2): rescues words that would otherwise be 'unk', never outvotes LEXICON.
    if lowered in lex.en_tier2 or any(
        s in lex.en_tier2 for s in _en_inflection_candidates(lowered)
    ):
        return "en"

    return "unk"


def _tag_tokens_internal(tokens: list[str]) -> tuple[list[TaggedToken], int]:
    lex = _load_lexicons()

    raw_tags = [_classify_token(tok, lex) for tok in tokens]
    n_ambiguous = sum(1 for t in raw_tags if t == "ambig")

    has_bangla_script = any(_BANGLA_LETTER_RE.search(tok) for tok in tokens)
    unambig_counts = Counter(t for t in raw_tags if t in {"bn", "en"})
    # In a Bengali-script matrix, Latin-script loanwords are script switches -> 'en'.
    # In a Latin-script matrix, ambiguous tokens resolve to the majority unambiguous language.
    matrix_lang: Literal["bn", "en"] = (
        "en"
        if has_bangla_script
        else ("bn" if unambig_counts["bn"] > unambig_counts["en"] else "en")
    )

    resolved: list[TaggedToken] = []
    for tok, tag in zip(tokens, raw_tags, strict=True):
        final_tag: Tag = matrix_lang if tag == "ambig" else tag
        resolved.append(TaggedToken(token=tok, tag=final_tag))

    return resolved, n_ambiguous


def tag_tokens(tokens: list[str]) -> list[TaggedToken]:
    """Tag each token as ``bn``, ``en``, ``ne``, ``univ``, or ``unk`` (deterministic)."""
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
    n_ne = sum(1 for t in tagged if t.tag == "ne")
    n_univ = sum(1 for t in tagged if t.tag == "univ")
    n_unk = sum(1 for t in tagged if t.tag == "unk")
    u = n_ne + n_univ + n_unk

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
        n_ne=n_ne,
        n_universal=n_univ,
        n_unknown=n_unk,
        n_ambiguous=n_ambiguous,
        dominant=dominant,
        field=field or cfg.default_field,
        tagger_version=cfg.tagger_version,
        lexicon_sha=lex.lexicon_sha,
    )
