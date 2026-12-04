"""C6: Deterministic Bangladeshi regional dialect injector.

Injects authentic customer phrasing variants across four regional varieties:
* ``sylheti``       (সিলেটি)
* ``chittagonian``  (চাঁটগাঁইয়া)
* ``noakhali``      (নোয়াখাইল্লা)
* ``barishali``     (বরিশাইল্লা)

Preserves all entity IDs, phone numbers, account numbers, and numeric amounts
verbatim so tasks remain deterministically solvable while testing regional
lexicon and morphosyntax robustness.
"""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass

__all__ = ["DIALECTS", "DialectInjector", "DialectResult", "inject_dialect"]

DIALECTS: tuple[str, ...] = ("sylheti", "chittagonian", "noakhali", "barishali")

_BANGLA_CHAR_RE = re.compile(r"[\u0980-\u09FF]")

# (standard_pattern, dialect_replacement) for Bangla script and romanized Banglish
_DIALECT_LEXICON: dict[str, dict[str, tuple[tuple[str, str], ...]]] = {
    "sylheti": {
        "bangla": (
            ("আপনি", "আফনে"),
            ("আপনার", "আফনার"),
            ("আমার", "আমার"),
            ("টাকা", "ট্যাখা"),
            ("কী", "কিতা"),
            ("কি", "কিতা"),
            ("কেন", "কেনে"),
            ("দেন", "দেউক্কা"),
            ("দিন", "দেউক্কা"),
            ("করেন", "করইন"),
            ("করুন", "করইন"),
            ("দেখেন", "দেখইন"),
            ("আছে", "আছে নি"),
            ("হয়েছে", "অইছে"),
            ("ভালো", "ভালা"),
            ("সব", "হকল"),
            ("ঠিক আছে", "আইচ্ছা"),
        ),
        "banglish": (
            ("apni", "afne"),
            ("apnar", "afnar"),
            ("taka", "tyakha"),
            ("koto", "koto tyakha"),
            ("ki", "kita"),
            ("keno", "kene"),
            ("kore din", "kori deukka"),
            ("korun", "koroin"),
            ("dekhen", "dekhhoin"),
            ("hoye geche", "oigese"),
            ("bhalo", "vala"),
            ("shob", "hokol"),
            ("thik ache", "aichcha"),
        ),
        "prefix_bn": (("ভাই সাব, ", "ভাই, হুনইন তো— "),),
        "prefix_en": (("bhai, ", "bhai hunoin to, "),),
    },
    "chittagonian": {
        "bangla": (
            ("আপনি", "অনে"),
            ("আপনার", "অনর"),
            ("আমার", "আঁর"),
            ("আমি", "আঁই"),
            ("টাকা", "টিয়া"),
            ("কথা", "হতা"),
            ("করেন", "গইজ্জুন"),
            ("করুন", "গরি দেউন"),
            ("দিন", "দেউন"),
            ("দেখেন", "চান"),
            ("হয়েছে", "অইয়ে"),
            ("কেমন", "ক্যান"),
            ("সব", "বেয়াগ্গুন"),
            ("এখন", "এহন"),
        ),
        "banglish": (
            ("apni", "one"),
            ("apnar", "onor"),
            ("amar", "ar"),
            ("ami", "ai"),
            ("taka", "tiya"),
            ("kotha", "hota"),
            ("kore din", "gori deun"),
            ("korun", "gorun"),
            ("kemon", "kyan"),
            ("hoye geche", "oiye"),
            ("ekhon", "ehon"),
        ),
        "prefix_bn": (("ভাই, ", "ভাই, অনে হুনুন না— "),),
        "prefix_en": (("bhai, ", "bhai one hunun na, "),),
    },
    "noakhali": {
        "bangla": (
            ("আপনি", "আন্নে"),
            ("আপনার", "আন্নের"),
            ("আমার", "মোর"),
            ("আমি", "মুই"),
            ("টাকা", "টাহা"),
            ("কেন", "কিল্লাই"),
            ("কি", "কিতা"),
            ("হয়েছে", "হইছে"),
            ("দেখেন", "দেহেন"),
            ("করেন", "করেন"),
            ("করে দিন", "করি দেন"),
            ("বললাম", "কইলাম"),
            ("এখন", "এহন"),
        ),
        "banglish": (
            ("apni", "anne"),
            ("apnar", "anner"),
            ("amar", "mor"),
            ("ami", "mui"),
            ("taka", "taha"),
            ("keno", "killai"),
            ("ki", "keta"),
            ("hoyeche", "hoise"),
            ("dekhen", "dehen"),
            ("kore din", "kori den"),
            ("bollam", "koilam"),
            ("ekhon", "ehon"),
        ),
        "prefix_bn": (("ভাই, ", "ভাই, আন্নে একটু দেহেন তো— "),),
        "prefix_en": (("bhai, ", "bhai anne ektu dehen to, "),),
    },
    "barishali": {
        "bangla": (
            ("আমাদের", "মোগো"),
            ("আমার", "মোর"),
            ("আমি", "মুই"),
            ("টাকা", "টাহা"),
            ("সেটা", "হেইয়া"),
            ("এটা", "এইয়া"),
            ("আজকে", "আইজ"),
            ("হবে", "হইবে"),
            ("বললাম", "কইলাম"),
            ("কীভাবে", "ক্যামনে"),
            ("করে দিন", "কইরা দেন না"),
            ("দেখেন", "দেহেন তো"),
        ),
        "banglish": (
            ("amader", "mogo"),
            ("amar", "mor"),
            ("ami", "mui"),
            ("taka", "taha"),
            ("sheta", "heiya"),
            ("eta", "eiya"),
            ("ajke", "aij"),
            ("hobe", "hoibe"),
            ("bollam", "koilam"),
            ("kivabe", "kyamne"),
            ("kore din", "koira den na"),
            ("dekhen", "dehen to"),
        ),
        "prefix_bn": (("ভাই, ", "ভাই, মোগো এইয়া একটু দেহেন তো— "),),
        "prefix_en": (("bhai, ", "bhai mogo eiya ektu dehen to, "),),
    },
}

_DIALECT_OPENERS: dict[str, dict[str, str]] = {
    "sylheti": {
        "bangla": "ভাই হুনইন, আমার ",
        "banglish": "bhai hunoin, amar ",
    },
    "chittagonian": {
        "bangla": "অনে একটু চান, আঁর ",
        "banglish": "one ektu chan, ar ",
    },
    "noakhali": {
        "bangla": "আন্নে একটু দেহেন তো, মোর ",
        "banglish": "anne ektu dehen to, mor ",
    },
    "barishali": {
        "bangla": "ভাই মোগো এইয়া দেখেন তো, ",
        "banglish": "bhai mogo eiya dekhen to, ",
    },
}


@dataclass(frozen=True)
class DialectResult:
    """Output of regional dialect injection."""

    original: str
    injected: str
    dialect: str
    replacements: tuple[str, ...]


def _rng_for(seed: str) -> random.Random:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


class DialectInjector:
    """Deterministic regional dialect injector for Condition C6."""

    def __init__(self, dialect: str = "auto") -> None:
        if dialect != "auto" and dialect not in DIALECTS:
            raise ValueError(f"dialect must be 'auto' or one of {DIALECTS}, got {dialect!r}")
        self.dialect = dialect

    def resolve_dialect(self, seed: str) -> str:
        if self.dialect != "auto":
            return self.dialect
        rng = _rng_for(f"c7-dialect:{seed}")
        return rng.choice(DIALECTS)

    def inject(self, text: str, *, seed: str = "c7") -> DialectResult:
        chosen = self.resolve_dialect(seed)
        if not text.strip():
            return DialectResult(original=text, injected=text, dialect=chosen, replacements=())

        is_bangla = len(_BANGLA_CHAR_RE.findall(text)) >= max(1, len(text) // 8)
        lex = _DIALECT_LEXICON[chosen]
        rules = lex["bangla"] if is_bangla else lex["banglish"]

        out = text
        applied: list[str] = []
        for src, dst in rules:
            if is_bangla:
                if src in out:
                    out = out.replace(src, dst)
                    applied.append(f"{src}->{dst}")
            else:
                pattern = re.compile(rf"\b{re.escape(src)}\b", re.IGNORECASE)
                if pattern.search(out):
                    out = pattern.sub(dst, out)
                    applied.append(f"{src}->{dst}")

        if not applied:
            opener_key = "bangla" if is_bangla else "banglish"
            opener = _DIALECT_OPENERS[chosen][opener_key]
            out = f"{opener}{out}"
            applied.append(f"opener:{chosen}")

        return DialectResult(
            original=text,
            injected=out,
            dialect=chosen,
            replacements=tuple(dict.fromkeys(applied)),
        )


def inject_dialect(text: str, *, dialect: str = "auto", seed: str = "c7") -> str:
    """Convenience function returning a dialect-injected utterance."""
    return DialectInjector(dialect=dialect).inject(text, seed=seed).injected
