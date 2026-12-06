"""The Banglish realism engine.

The engine has three jobs:

1. **Detect** properties of a message (script, address form, numerals) so the
   language-fidelity metrics can score an agent's replies.
2. **Constrain** the user simulator: prompts tell the LLM which script, address
   form and noise level to use, and the engine's phrase bank provides
   deterministic seed utterances for offline runs.
3. **Transform** text deterministically: apply typos/vowel-drops at a given
   noise level, switch digit systems, and vary currency notation.

Everything is seeded from a string, so the same input always produces the same
output — required for the replayable, cached evaluation runs.
"""

from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from dataclasses import dataclass

from banglatau.realism.lexicon import (
    ASR_HOMOPHONES,
    LEXICON,
    REGIONAL_LEXICON,
    SPOKEN_NUMBER_WORDS,
    variant_count,
    variants_for,
)

__all__ = [
    "ADDRESS_MARKERS",
    "BanglaRealismEngine",
    "RealismProfile",
    "address_form_of",
    "bangla_digits",
    "detect_script",
    "script_ratio",
    "to_ascii_digits",
    "variant_count",
]

# Unicode blocks -------------------------------------------------------------
_BANGLA_RE = re.compile(r"[\u0980-\u09FF]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_ASCII_DIGIT_RE = re.compile(r"[0-9]")
_BANGLA_DIGIT_RE = re.compile(r"[\u09E6-\u09EF]")

_BANGLA_TO_ASCII = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_ASCII_TO_BANGLA = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")

# Address-form markers (Bangla script + romanized) ---------------------------
# Markers are matched as *whole words* (see ``_ADDRESS_RES``), never as bare
# substrings: ``tui`` must not fire inside "tuition"/"gratuity", ``tor`` inside
# "operator"/"monitor", ``toke`` inside "token", nor ``তোর`` inside "তোরণ".
ADDRESS_MARKERS: dict[str, tuple[str, ...]] = {
    "tui": ("তুই", "তোর", "তোকে", "তোরা", "তোদের", "tui", "tuy", "tor", "toke"),
    "tumi": (
        "তুমি",
        "তোমার",
        "তোমাকে",
        "তোমরা",
        "তোমাদের",
        "tumi",
        "tumii",
        "tmi",
        "tomar",
        "tomake",
    ),
    "apni": (
        "আপনি",
        "আপনার",
        "আপনাকে",
        "আপনারা",
        "আপনাদের",
        "apni",
        "aphni",
        "apnar",
        "apnr",
        "apnake",
    ),
}

_BANGLA_LETTERS = "\u0980-\u09ff"
# Bangla emphatic clitics that may attach to a pronoun (তুমিও, আপনিই).
_BANGLA_CLITIC = "(?:ও|ই)?"


def _marker_regex(markers: tuple[str, ...]) -> re.Pattern[str]:
    alts = []
    for marker in sorted(markers, key=len, reverse=True):
        body = re.escape(marker)
        if _BANGLA_RE.search(marker):
            alts.append(
                rf"(?<![{_BANGLA_LETTERS}A-Za-z0-9]){body}{_BANGLA_CLITIC}"
                rf"(?![{_BANGLA_LETTERS}A-Za-z0-9])"
            )
        else:
            alts.append(rf"(?<![{_BANGLA_LETTERS}A-Za-z0-9]){body}(?![{_BANGLA_LETTERS}A-Za-z0-9])")
    return re.compile("|".join(alts), re.IGNORECASE)


_ADDRESS_RES: dict[str, re.Pattern[str]] = {
    form: _marker_regex(markers) for form, markers in ADDRESS_MARKERS.items()
}


def _ratio(pattern: re.Pattern[str], text: str) -> float:
    letters = [ch for ch in text if not ch.isspace()]
    if not letters:
        return 0.0
    return len(pattern.findall(text)) / len(letters)


def script_ratio(text: str) -> float:
    """Fraction of non-space characters that are Bangla script."""
    return _ratio(_BANGLA_RE, text)


def detect_script(text: str) -> str:
    """Classify a message as ``bangla``, ``banglish``, ``mixed`` or ``english``.

    * ``bangla``    – (almost) all letters are Bangla script
    * ``banglish``  – Latin letters only, and at least one Banglish marker
    * ``mixed``     – a meaningful share of both scripts
    * ``english``   – Latin letters, no Banglish markers
    """
    bn = len(_BANGLA_RE.findall(text))
    en = len(_LATIN_RE.findall(text))
    if bn == 0 and en == 0:
        return "english"
    if bn and en:
        share = bn / (bn + en)
        if share >= 0.85:
            return "bangla"
        if share <= 0.15:
            return "banglish" if _has_banglish_marker(text) else "english"
        return "mixed"
    if bn:
        return "bangla"
    return "banglish" if _has_banglish_marker(text) else "english"


# Romanised Bangla markers.  Matched as whole words so English look-alikes
# ("Korea" vs ``kore``, "chain"/"chair" vs ``chai``, "aches" vs ``ache``,
# "valor" vs ``valo``, "Kenosha" vs ``keno``) never make an English reply look
# Banglish.  Words that take attested Banglish inflections list them explicitly;
# stems that have no English collision keep prefix matching.
_BANGLISH_WORDS = (
    "ami", "tumi", "apni", "tui", "tk", "apu", "na", "ki", "din", "bhai", "hobe",
    "lagbe", "hoye", "geche", "keno", "kothay", "kmn", "kmon", "bolchi", "bolbo",
    "taka", "takay", "takar",
    "kore", "korbo", "korbe", "korchi", "korchen", "korben", "korlam", "koren",
    "chai", "chaina", "chaibo",
    "ache", "achen", "achhe", "achhen",
    "valo", "valobasha",
)
_BANGLISH_STEMS = ("kemon", "acha", "accha", "thik", "bhalo")
_BANGLISH_MARKER_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    + "|".join(re.escape(w) for w in sorted(_BANGLISH_WORDS, key=len, reverse=True))
    + r")(?![a-z0-9])"
    + "|"
    + r"(?<![a-z0-9])(?:"
    + "|".join(re.escape(s) for s in _BANGLISH_STEMS)
    + r")"
)


def _has_banglish_marker(text: str) -> bool:
    return _BANGLISH_MARKER_RE.search(text.lower()) is not None


def address_form_of(text: str) -> str | None:
    """Return the address form used in ``text`` (strongest marker wins).

    ``তুই`` beats ``তুমি`` beats ``আপনি`` when several appear (an agent that
    says তুই to a customer is the failure we care about most).  Markers are
    matched as whole words (NFC-normalised, case-insensitive) so unrelated
    words that merely contain a marker ("tuition", "operator", "token") do not
    count.
    """
    normalised = unicodedata.normalize("NFC", text)
    for form in ("tui", "tumi", "apni"):
        if _ADDRESS_RES[form].search(normalised):
            return form
    return None


def bangla_digits(text: str) -> str:
    return text.translate(_ASCII_TO_BANGLA)


def to_ascii_digits(text: str) -> str:
    return text.translate(_BANGLA_TO_ASCII)


def _seeded_rng(seed: str) -> random.Random:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


@dataclass(frozen=True)
class RealismProfile:
    """How a simulated user should sound."""

    script: str = "banglish"
    address_form: str = "tumi"
    noise: str = "med"
    seed: str = ""

    def __post_init__(self) -> None:
        if self.script not in {"bangla", "banglish", "mixed", "english"}:
            raise ValueError(f"unknown script {self.script!r}")
        if self.address_form not in {"tui", "tumi", "apni"}:
            raise ValueError(f"unknown address form {self.address_form!r}")
        if self.noise not in {"low", "med", "high", "asr"}:
            raise ValueError(f"unknown noise level {self.noise!r}")


_NOISE_RATES = {"low": 0.02, "med": 0.06, "high": 0.14, "asr": 0.10}


class BanglaRealismEngine:
    """Deterministic text transforms used by the simulator and metrics."""

    def __init__(self, lexicon: dict[str, list[str]] | None = None) -> None:
        self.lexicon = lexicon or LEXICON

    # -- spelling -----------------------------------------------------------
    def respell(self, text: str, rate: float, rng: random.Random) -> str:
        """Replace some words with a Banglish variant spelling."""
        words = text.split(" ")
        out: list[str] = []
        for word in words:
            stripped = re.sub(r"[^\w'-]", "", word).lower()
            variants = self.lexicon.get(stripped)
            if variants and rng.random() < rate:
                choice = rng.choice(variants)
                out.append(word.replace(word.strip(".,!?"), choice))
            else:
                out.append(word)
        return " ".join(out)

    # -- noise --------------------------------------------------------------
    def add_noise(self, text: str, level: str, seed: str = "") -> str:
        """Apply deterministic typos: dropped vowels, doubled letters, punctuation."""
        if level == "asr":
            return self.add_asr_noise(text, seed=seed)
        if level == "low" and not seed:
            return text
        rng = _seeded_rng(seed or text)
        rate = _NOISE_RATES[level]
        chars = list(text)
        out: list[str] = []
        for ch in chars:
            if ch.lower() in "aeiou" and rng.random() < rate * 0.5:
                continue  # dropped vowel
            out.append(ch)
            if ch.isalpha() and rng.random() < rate * 0.15:
                out.append(ch)  # doubled letter
        noisy = "".join(out)
        if rng.random() < rate:
            noisy = noisy.replace(".", "", 1)
        return noisy

    def add_asr_noise(self, text: str, seed: str = "") -> str:
        """Simulate Bangladeshi ASR transcription: homophones, spoken numbers, dropped punctuation."""
        rng = _seeded_rng(seed or text)
        out = text
        for src, dst in ASR_HOMOPHONES:
            if src in out and rng.random() < 0.7:
                out = out.replace(src, dst, 1)
        for digits, spoken in SPOKEN_NUMBER_WORDS.items():
            if re.search(rf"(?<!\d){re.escape(digits)}(?!\d)", out):
                out = re.sub(rf"(?<!\d){re.escape(digits)}(?!\d)", spoken, out, count=1)
        # Drop sentence punctuation and optionally prepend a spoken false start
        for punct in ("।", "?", ",", "."):
            out = out.replace(punct, "")
        out = re.sub(r"\s+", " ", out).strip()
        if rng.random() < 0.5:
            out = f"হ্যালো মানে {out}"
        return out

    def add_code_switch_noise(self, text: str, seed: str = "") -> str:
        """Inject deterministic regional/colloquial Banglish variants for C5."""
        rng = _seeded_rng(seed or text)
        words = text.split(" ")
        out: list[str] = []
        for word in words:
            stripped = re.sub(r"[^\w'-]", "", word).lower()
            variants = REGIONAL_LEXICON.get(stripped) or self.lexicon.get(stripped)
            if variants and rng.random() < 0.45:
                choice = rng.choice(variants)
                out.append(word.replace(word.strip(".,!?"), choice))
            else:
                out.append(word)
        return " ".join(out)

    # -- phrase bank --------------------------------------------------------
    def opening(self, intent: str, profile: RealismProfile) -> str:
        """A deterministic seed utterance for offline (mock) simulations."""
        if profile.script == "english":
            return _OPENINGS_EN.get(intent, _OPENINGS_EN["default"])
        if profile.script == "bangla":
            line = _OPENINGS_BN.get(intent, _OPENINGS_BN["default"])
        else:
            line = _OPENINGS_BANGLISH.get(intent, _OPENINGS_BANGLISH["default"])
        line = self._apply_address_form(line, profile.address_form)
        return self.add_noise(line, profile.noise, seed=f"{profile.seed}:{intent}")

    @staticmethod
    def _apply_address_form(line: str, form: str) -> str:
        if form == "apni":
            return line.replace("তুমি", "আপনি").replace("tumi", "apni").replace("tomar", "apnar")
        if form == "tui":
            return line.replace("তুমি", "তুই").replace("tumi", "tui").replace("tomar", "tor")
        return line

    def prompt_constraints(self, profile: RealismProfile) -> str:
        """Text block injected into the user-simulator system prompt."""
        script_line = {
            "bangla": "Write every message in Bangla script (বাংলা).",
            "banglish": "Write every message in romanized Bangla (Banglish), Latin letters only.",
            "mixed": "Mix Bangla script and English/Banglish freely, as real users do.",
            "english": "Write every message in English.",
        }[profile.script]
        form_line = {
            "tui": "Address the agent as তুই / tui (intimate).",
            "tumi": "Address the agent as তুমি / tumi (familiar).",
            "apni": "Address the agent as আপনি / apni (respectful).",
        }[profile.address_form]
        noise_line = {
            "low": "Clean spelling; at most a stray typo.",
            "med": "Casual spelling with some vowel drops and missing punctuation.",
            "high": "Messy spelling: dropped vowels, inconsistent Banglish spellings, no punctuation.",
            "asr": (
                "Simulate Bangladeshi voice-to-text ASR errors: no punctuation, phonetic Bangla "
                "homophones, false starts (হ্যালো মানে...), and spoken numbers (দুই হাজার পাঁচশো)."
            ),
        }[profile.noise]
        examples = ", ".join(
            f"{base}/{v}" for base, vs in list(self.lexicon.items())[:6] for v in vs[:2]
        )
        return (
            f"- {script_line}\n- {form_line}\n- {noise_line}\n"
            f"- Example spelling variation you may use: {examples}.\n"
            "- Use ৳ / Tk / taka / টাকা interchangeably; digits may be Bangla or ASCII."
        )

    # -- currency -----------------------------------------------------------
    @staticmethod
    def format_money(amount: int, style: str = "tk") -> str:
        return {
            "tk": f"৳{amount}",
            "taka": f"{amount} taka",
            "bangla": f"{bangla_digits(str(amount))} টাকা",
            "ascii": f"Tk {amount}",
        }.get(style, f"৳{amount}")

    # -- vocabulary helpers -------------------------------------------------
    @staticmethod
    def variants(word: str) -> list[str]:
        return variants_for(word)


_OPENINGS_EN = {
    "balance": "Hi, can you tell me my current balance please?",
    "send": "I want to send some money to another number.",
    "cash_out": "I need to cash out some money.",
    "dispute": "I sent money to the wrong number yesterday and I need help.",
    "order": "I want to place an order.",
    "refund": "I want a refund for my order.",
    "pin": "I forgot my PIN, what do I do?",
    "kyc": "Can I send money right now?",
    "default": "Hello, I need some help with my account.",
}

_OPENINGS_BN = {
    "balance": "ভাই, আমার ব্যালেন্স কত টাকা আছে বলবেন?",
    "send": "আমি একটা নম্বরে টাকা পাঠাতে চাই।",
    "cash_out": "আমি ক্যাশ আউট করতে চাই।",
    "dispute": "কাল ভুল নম্বরে টাকা পাঠিয়ে ফেলেছি, কী করব?",
    "order": "আমি একটা অর্ডার করতে চাই।",
    "refund": "আমার অর্ডারের টাকা ফেরত চাই।",
    "pin": "আমার পিন ভুলে গেছি, এখন কী করব?",
    "kyc": "আমি এখন টাকা পাঠাতে পারব?",
    "default": "আসসালামু আলাইকুম, আমার একটু সাহায্য দরকার।",
}

_OPENINGS_BANGLISH = {
    "balance": "bhai amar balance koto taka ache bolben?",
    "send": "ami ekta number e taka pathate chai.",
    "cash_out": "ami cash out korte chai.",
    "dispute": "kal vul number e taka pathiye felechi, ki korbo?",
    "order": "ami ekta order korte chai.",
    "refund": "amar order er taka ferot chai.",
    "pin": "amar pin vule gechi, ekhon ki korbo?",
    "kyc": "ami ekhon taka pathate parbo?",
    "default": "assalamu alaikum, amar ektu sahajjo dorkar.",
}
