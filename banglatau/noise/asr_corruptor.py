"""C6: Deterministic Bangla/Banglish phonetic ASR corruptor & spoken number generator.

Simulates real automatic speech recognition (Whisper/Google Bengali ASR) errors
seen in Bangladeshi customer voice-support pipelines:

* Bangla sibilant/aspirated/retroflex confusions (শ/ষ/স, ভ/ব, ফ/প, ড/দ, ড়/র)
* Banglish consonant/vowel phonetic merges (sh->s, bh->v, ph->f, th->t, o->u)
* Spoken number variations ("এক হাজার" / "ek hajar", "পাঁচশো" / "pachsho",
  digit-by-digit phone/NID readings)
* Word boundary splits/merges on domain terms ("shapla pay" -> "shaplapay")

All transformations are purely deterministic given ``seed``.
"""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass

__all__ = ["ASRCorruptor", "ASRResult", "corrupt_asr"]

_BANGLA_TO_ASCII = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

_BANGLA_PHONETIC_PAIRS: tuple[tuple[str, str], ...] = (
    ("শ", "স"),
    ("ষ", "শ"),
    ("স", "শ"),
    ("ভ", "ব"),
    ("ফ", "প"),
    ("থ", "ত"),
    ("ধ", "দ"),
    ("ড়", "র"),
    ("ঢ়", "র"),
    ("ণ", "ন"),
    ("য", "জ"),
    ("ঙ", "ং"),
)

_BANGLISH_PHONETIC_RULES: tuple[tuple[str, str], ...] = (
    ("sh", "s"),
    ("bh", "v"),
    ("ph", "f"),
    ("th", "t"),
    ("dh", "d"),
    ("kh", "k"),
    ("ch", "c"),
    ("gh", "g"),
    ("oo", "u"),
    ("ee", "i"),
)

_BOUNDARY_CONFUSIONS: tuple[tuple[str, str], ...] = (
    ("shapla pay", "shaplapay"),
    ("Shapla Pay", "ShaplaPay"),
    ("cash out", "kash out"),
    ("Cash out", "Kash out"),
    ("send money", "sendmoney"),
    ("Kodom Bank", "KodomBank"),
    ("Megh Telecom", "MeghTelecom"),
    ("KenaBazaar", "Kena Bazar"),
    ("শাপলা পে", "শাপলাপে"),
    ("ক্যাশ আউট", "ক্যাস আউট"),
    ("সেন্ড মানি", "স্যান্ড মানি"),
    ("ব্যালেন্স", "ব্যালান্স"),
)

_SPOKEN_AMOUNTS_BN: dict[str, tuple[str, ...]] = {
    "100": ("একশো", "একশ"),
    "200": ("দুইশো", "দুইশ"),
    "250": ("আড়াইশো", "দুইশো পঞ্চাশ"),
    "300": ("তিনশো", "তিনশ"),
    "500": ("পাঁচশো", "পাঁচশ"),
    "1000": ("এক হাজার", "হাজার"),
    "1500": ("দেড় হাজার", "এক হাজার পাঁচশো"),
    "2000": ("দুই হাজার", "দু হাজার"),
    "2500": ("আড়াই হাজার", "পঁচিশশো"),
    "3000": ("তিন হাজার",),
    "5000": ("পাঁচ হাজার",),
    "10000": ("দশ হাজার",),
    "15000": ("পনেরো হাজার",),
    "20000": ("বিশ হাজার",),
    "25000": ("পঁচিশ হাজার",),
    "50000": ("পঞ্চাশ হাজার",),
}

_SPOKEN_AMOUNTS_BANGLISH: dict[str, tuple[str, ...]] = {
    "100": ("ek sho", "eksho"),
    "200": ("dui sho", "duisho"),
    "250": ("arai sho", "araisho"),
    "300": ("tin sho", "tinsho"),
    "500": ("pach sho", "pachsho"),
    "1000": ("ek hajar", "1k"),
    "1500": ("der hajar", "ek hajar pachsho"),
    "2000": ("dui hajar", "du hajar"),
    "2500": ("arai hajar", "pochish sho"),
    "3000": ("tin hajar", "3k"),
    "5000": ("pach hajar", "5k"),
    "10000": ("dosh hajar", "10k"),
    "15000": ("ponero hajar",),
    "20000": ("bish hajar",),
    "25000": ("pochish hajar",),
    "50000": ("ponchash hajar",),
}

_DIGIT_WORDS_BN: dict[str, str] = {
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
}

_DIGIT_WORDS_EN: dict[str, str] = {
    "0": "zero",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
    "7": "seven",
    "8": "eight",
    "9": "nine",
}

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9\-])[0-9০-৯]{3,11}(?![A-Za-z0-9\-])")
_BANGLA_CHAR_RE = re.compile(r"[\u0980-\u09FF]")


@dataclass(frozen=True)
class ASRResult:
    """Output of deterministic ASR perturbation."""

    original: str
    corrupted: str
    applied_rules: tuple[str, ...]
    seed: str


def _rng_for(seed: str) -> random.Random:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _spoken_number(token: str, *, is_bangla: bool, rng: random.Random) -> tuple[str, str] | None:
    ascii_num = token.translate(_BANGLA_TO_ASCII)
    # 11-digit phone number -> spoken digit groups / space-separated ASR segmentation
    if len(ascii_num) == 11 and ascii_num.startswith("01"):
        if is_bangla:
            prefix = " ".join(_DIGIT_WORDS_BN[d] for d in ascii_num[:3])
            rest = f"{ascii_num[3:7]} {ascii_num[7:]}"
            return f"{prefix} {rest}", "spoken_phone_bn"
        prefix = " ".join(_DIGIT_WORDS_EN[d] for d in ascii_num[:3])
        rest = f"{ascii_num[3:7]} {ascii_num[7:]}"
        return f"{prefix} {rest}", "spoken_phone_en"

    # 4-digit NID last4 or year-like number -> spoken digits
    if len(ascii_num) == 4 and ascii_num not in _SPOKEN_AMOUNTS_BN:
        mapping = _DIGIT_WORDS_BN if is_bangla else _DIGIT_WORDS_EN
        return " ".join(mapping[d] for d in ascii_num), "spoken_digits"

    # Monetary amounts
    bank = _SPOKEN_AMOUNTS_BN if is_bangla else _SPOKEN_AMOUNTS_BANGLISH
    if ascii_num in bank:
        return rng.choice(bank[ascii_num]), "spoken_amount"
    return None


class ASRCorruptor:
    """Deterministic Bangla/Banglish ASR perturbation engine (Condition C6)."""

    def __init__(self, severity: str = "med") -> None:
        if severity not in ("low", "med", "high"):
            raise ValueError(f"severity must be low|med|high, got {severity!r}")
        self.severity = severity

    def corrupt(self, text: str, *, seed: str = "c6") -> ASRResult:
        if not text.strip():
            return ASRResult(original=text, corrupted=text, applied_rules=(), seed=seed)

        rng = _rng_for(f"c6:{self.severity}:{seed}:{text}")
        out = text
        rules: list[str] = []
        is_bangla = len(_BANGLA_CHAR_RE.findall(text)) >= max(1, len(text) // 8)

        # 1. Word-boundary splits / merges
        for src, dst in _BOUNDARY_CONFUSIONS:
            if src in out:
                out = out.replace(src, dst)
                rules.append(f"boundary:{src}->{dst}")

        # 2. Spoken number variations (controlled by severity)
        prob_num = {"low": 0.4, "med": 0.75, "high": 1.0}[self.severity]

        def _replace_num(match: re.Match[str]) -> str:
            tok = match.group(0)
            if rng.random() > prob_num:
                return tok
            spoken = _spoken_number(tok, is_bangla=is_bangla, rng=rng)
            if spoken is None:
                return tok
            rep, rule = spoken
            rules.append(rule)
            return rep

        out = _NUMBER_RE.sub(_replace_num, out)

        # 3. Phonetic substitutions on non-ID words
        prob_phon = {"low": 0.25, "med": 0.5, "high": 0.85}[self.severity]
        tokens = out.split(" ")
        new_tokens: list[str] = []
        for tok in tokens:
            # Never corrupt alphanumeric IDs like O1001, TXN-9001, A1001001, SKU-1001
            if any(ch.isdigit() for ch in tok) or tok.isupper() or "-" in tok:
                new_tokens.append(tok)
                continue
            mutated = tok
            if is_bangla and rng.random() < prob_phon:
                for src, dst in _BANGLA_PHONETIC_PAIRS:
                    if src in mutated:
                        mutated = mutated.replace(src, dst, 1)
                        rules.append(f"bn_phon:{src}->{dst}")
                        break
            elif not is_bangla and rng.random() < prob_phon:
                low_tok = mutated.lower()
                for src, dst in _BANGLISH_PHONETIC_RULES:
                    if src in low_tok:
                        idx = low_tok.index(src)
                        mutated = mutated[:idx] + dst + mutated[idx + len(src) :]
                        rules.append(f"en_phon:{src}->{dst}")
                        break
            new_tokens.append(mutated)
        out = " ".join(new_tokens)

        # 4. Hesitation filler on med/high severity if no rules fired yet or high noise
        if (self.severity == "high" or not rules) and rng.random() < 0.8:
            filler = "মানে " if is_bangla else "uh "
            out = f"{filler}{out}"
            rules.append("hesitation_filler")

        return ASRResult(
            original=text,
            corrupted=out,
            applied_rules=tuple(dict.fromkeys(rules)),
            seed=seed,
        )


def corrupt_asr(text: str, *, seed: str = "c6", severity: str = "med") -> str:
    """Convenience function returning the ASR-corrupted utterance string."""
    return ASRCorruptor(severity=severity).corrupt(text, seed=seed).corrupted
