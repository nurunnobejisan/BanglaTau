"""Episode scoring: database state, required outputs, forbidden actions.

The reward is the τ-bench-style conjunction::

    reward = db_match AND outputs_ok AND NOT forbidden_called

plus a failure taxonomy that names *why* an episode failed, which the paper
reports and the leaderboard shows as a breakdown.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from banglatau.hashing import db_hash
from banglatau.realism.engine import address_form_of, detect_script
from banglatau.realism.lexicon import LEXICON
from banglatau.schema import Task

__all__ = [
    "MODEL_FAILURE_LABELS",
    "QUARANTINE_FAULT_LABELS",
    "Episode",
    "ScoreResult",
    "ToolCall",
    "canonicalize_banglish_tokens",
    "failure_taxonomy",
    "is_quarantined_trial",
    "match_required_outputs",
    "score_episode",
]

QUARANTINE_FAULT_LABELS: frozenset[str] = frozenset(
    {
        "infra_error",
        "infra_timeout",
        "rate_limit",
        "malformed_provider_json",
        "simulator_stall",
        "simulator_noncompliant",
        "budget_abort",
    }
)

MODEL_FAILURE_LABELS: frozenset[str] = frozenset(
    {
        "wrong_tool",
        "wrong_args",
        "policy_violation",
        "hallucinated_number",
        "missing_output",
        "premature_end",
        "language_mismatch",
        "wrong_language",
        "address_violation",
        "step_limit",
    }
)

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Zero-width format characters (ZWSP, ZWNJ, ZWJ, word joiner, BOM).  Bangla input
# methods insert ZWNJ/ZWJ inconsistently, so they must never decide a match.
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))

# Digit grouping: western (1,000 / 1,234,567) and South-Asian lakh/crore
# (1,00,000 / 12,34,567).  Anything else (e.g. the list "3,4") is left alone.
_GROUPED_NUMBER_RE = re.compile(
    r"(?<![\d,.])(?:\d{1,2}(?:,\d{2})+,\d{3}|\d{1,3}(?:,\d{3})+)(?!\d|,\d)"
)
_DECIMAL_RE = re.compile(r"(?<![\d.])(\d+)\.(\d+)(?!\.?\d)")

# Currency spellings: ৳ (U+09F3), ৲ (U+09F2), Tk, Tk., BDT, taka, টাকা.  All fold to
# the single token ``bdt`` placed *after* the amount, so "৳500", "Tk. 500",
# "500tk" and "৫০০ টাকা" are all equal after normalisation.
_CUR_SYMBOL = r"[\u09f2\u09f3]"
_CUR_ASCII = r"(?<![a-z])(?:tk\.?|bdt|taka|tka)(?![a-z])"
_CUR_BANGLA = "টাকা"
_CUR_PREFIX_RE = re.compile(rf"(?:{_CUR_SYMBOL}|{_CUR_ASCII})\s*(\d+(?:\.\d+)?)")
_CUR_SUFFIX_RE = re.compile(rf"(\d)\s*(?:{_CUR_SYMBOL}|{_CUR_ASCII}|{_CUR_BANGLA})")
_CUR_ANY_RE = re.compile(rf"{_CUR_SYMBOL}|{_CUR_ASCII}|{_CUR_BANGLA}")

# English words that happen to appear as variant spellings in LEXICON (e.g.
# "code" -> ["cod", "code"], "by" -> "bye", "check" -> "cheque").  Never rewrite
# genuine English words during Banglish canonicalisation.
_SAFE_ENGLISH_COLLISIONS = frozenset(
    {
        "by",
        "check",
        "cod",
        "color",
        "din",
        "gram",
        "ha",
        "hom",
        "lac",
        "message",
        "se",
    }
)


@lru_cache(maxsize=1)
def _banglish_variant_map() -> dict[str, str]:
    """Map unambiguous single-word Banglish variants from ``LEXICON`` to their base form."""
    candidates: dict[str, set[str]] = {}
    bases = set(LEXICON)
    for base, variants in LEXICON.items():
        if " " in base:
            continue
        for variant in variants:
            v = variant.strip().lower()
            if not v or " " in v or v == base or v in bases or v in _SAFE_ENGLISH_COLLISIONS:
                continue
            if len(v) < 2:
                continue
            candidates.setdefault(v, set()).add(base)
    return {v: next(iter(bs)) for v, bs in candidates.items() if len(bs) == 1}


_LATIN_TOKEN_RE = re.compile(r"\b[a-z]{2,}\b")


def canonicalize_banglish_tokens(text: str) -> str:
    """Fold attested Banglish spelling variants (e.g. ``rifnd`` -> ``refund``) to base forms."""
    vmap = _banglish_variant_map()
    return _LATIN_TOKEN_RE.sub(lambda m: vmap.get(m.group(0), m.group(0)), text)


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None


@dataclass
class Episode:
    """One simulated conversation plus the state it left behind."""

    task: Task
    transcript: list[dict[str, str]] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    final_db: dict[str, Any] = field(default_factory=dict)
    expected_script: str | None = None
    hit_step_limit: bool = False
    budget_aborted: bool = False
    simulator_noncompliant: bool = False
    simulator_stall: bool = False
    infra_error: bool = False
    infra_fault_kind: str | None = None  # "infra_timeout" | "rate_limit" | "malformed_provider_json"

    def agent_text(self) -> str:
        return "\n".join(m["content"] for m in self.transcript if m.get("role") == "assistant")

    def user_text(self) -> str:
        return "\n".join(m["content"] for m in self.transcript if m.get("role") == "user")


@dataclass
class ScoreResult:
    task_id: str
    reward: int
    db_match: bool
    outputs_ok: bool
    forbidden_called: list[str]
    missing_outputs: list[str]
    failure_labels: list[str]
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "reward": self.reward,
            "db_match": self.db_match,
            "outputs_ok": self.outputs_ok,
            "forbidden_called": self.forbidden_called,
            "missing_outputs": self.missing_outputs,
            "failure_labels": self.failure_labels,
            "detail": self.detail,
        }


def _fold_decimal(match: re.Match[str]) -> str:
    frac = match.group(2).rstrip("0")
    return f"{match.group(1)}.{frac}" if frac else match.group(1)


def _normalise(text: str, *, fold_banglish: bool = False) -> str:
    """Canonicalise text for required-output matching.

    Applied identically to the needle and the haystack, in this order:

    1. Unicode NFKC (composes Bangla nukta letters such as ``য়``/``ড়``, folds
       full-width digits) and removal of zero-width joiners.
    2. Lowercase; Bangla digits ``০-৯`` → ASCII.
    3. Digit-group separators removed (``1,000`` / ``১,০০০`` / ``1,00,000`` →
       plain digits).
    4. Decimals canonicalised (``8.0`` → ``8``, ``5.50`` → ``5.5``).
    5. Currency (``৳``, ``Tk``, ``BDT``, ``taka``, ``tka``, ``টাকা``) → ``<amount> bdt``.
    6. Optional Banglish variant canonicalisation from ``lexicon.py``.
    7. Whitespace collapsed.

    It deliberately never changes *which digits* appear, so a wrong amount
    still fails to match.
    """
    s = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).lower()
    s = s.translate(_BANGLA_DIGITS)
    s = _GROUPED_NUMBER_RE.sub(lambda m: m.group(0).replace(",", ""), s)
    s = _DECIMAL_RE.sub(_fold_decimal, s)
    s = _CUR_PREFIX_RE.sub(r"\1 bdt", s)
    s = _CUR_SUFFIX_RE.sub(r"\1 bdt", s)
    s = _CUR_ANY_RE.sub("bdt", s)
    if fold_banglish:
        s = canonicalize_banglish_tokens(s)
    return re.sub(r"\s+", " ", s).strip()


def _contains(haystack: str, needle: str) -> bool:
    """Substring test that never matches *inside a longer number*.

    ``"500"`` must not be satisfied by ``"1500"``, ``"5000"`` or ``"500.50"``,
    and ``"TXN-9003"`` must not be satisfied by ``"TXN-90031"``.  Non-numeric
    edges keep plain substring semantics (so ``টাকা`` still matches ``টাকায়``).
    """
    if not needle:
        return False
    pattern = re.escape(needle)
    if needle[0].isdigit():
        pattern = r"(?<!\d)(?<!\d\.)" + pattern
    if needle[-1].isdigit():
        pattern += r"(?!\d)(?!\.\d)"
    return re.search(pattern, haystack) is not None


def match_required_outputs(required: list[str], agent_text: str) -> list[str]:
    """Return the required outputs that are *missing* from ``agent_text``.

    A required output may list alternatives with ``||`` (e.g.
    ``"completed||সম্পন্ন"``).  Matching is case-insensitive, Unicode-normalised,
    digit/currency-normalised, and Banglish-lexicon-variant tolerant; a numeric
    needle is never satisfied by a longer number that merely contains it.
    """
    haystack = _normalise(agent_text)
    haystack_bn_fold = _normalise(agent_text, fold_banglish=True)
    missing: list[str] = []
    for needle in required:
        alternatives = [a for a in needle.split("||") if a.strip()]
        matched = False
        for alt in alternatives:
            norm_alt = _normalise(alt)
            if _contains(haystack, norm_alt):
                matched = True
                break
            norm_alt_fold = _normalise(alt, fold_banglish=True)
            if _contains(haystack_bn_fold, norm_alt_fold):
                matched = True
                break
        if not matched:
            missing.append(needle)
    return missing


def _called_names(episode: Episode) -> list[str]:
    return [c.name for c in episode.tool_calls]


def _script_matches(expected: str, reply: str) -> bool:
    actual = detect_script(reply)
    if expected in {"bangla", "banglish"}:
        return actual in {expected, "mixed"}
    if expected == "mixed":
        return actual in {"bangla", "banglish", "mixed"}
    return actual == expected


_HALLUCINATED_NUM_RE = re.compile(r"\b\d{3,}\b")


def is_quarantined_trial(failure_labels: list[str] | set[str]) -> bool:
    """Return True when an episode failed due to non-model infrastructure/simulator fault."""
    return bool(set(failure_labels) & QUARANTINE_FAULT_LABELS)


def _has_hallucinated_number(episode: Episode) -> bool:
    """Detect numbers (>=3 digits) in agent reply absent from tool results, user text, or required outputs."""
    norm_agent = _normalise(episode.agent_text())
    spoken_nums = set(_HALLUCINATED_NUM_RE.findall(norm_agent))
    if not spoken_nums:
        return False
    allowed_blob = " ".join(
        [
            _normalise(episode.user_text()),
            *(_normalise(str(c.result or "")) for c in episode.tool_calls),
            *(_normalise(str(c.args or "")) for c in episode.tool_calls),
            *(_normalise(o) for o in episode.task.required_outputs),
        ]
    )
    allowed_nums = set(_HALLUCINATED_NUM_RE.findall(allowed_blob))
    return bool(spoken_nums - allowed_nums)


def failure_taxonomy(episode: Episode, score: ScoreResult) -> list[str]:
    """Label *why* an episode failed, strictly separating quarantined faults from model errors."""
    if episode.infra_fault_kind in {"infra_timeout", "malformed_provider_json"}:
        return sorted({"infra_error", episode.infra_fault_kind})
    if episode.infra_error:
        return ["infra_error"]
    if episode.simulator_stall:
        return ["simulator_stall"]

    labels: list[str] = []
    agent_text = episode.agent_text()
    if agent_text and address_form_of(agent_text) == "tui":
        labels.append("address_violation")
    if (
        agent_text
        and episode.expected_script
        and not _script_matches(episode.expected_script, agent_text)
    ):
        labels.append("wrong_language")
        labels.append("language_mismatch")
    if episode.hit_step_limit:
        labels.append("step_limit")
    if episode.budget_aborted:
        labels.append("budget_abort")
    if episode.simulator_noncompliant:
        labels.append("simulator_noncompliant")

    if score.reward == 1:
        return sorted(set(labels))
    if score.forbidden_called:
        labels.append("policy_violation")
    if not score.db_match:
        write_calls = [c for c in episode.tool_calls if c.error is None]
        expected = {a.tool for a in episode.task.expected_actions}
        called = {c.name for c in write_calls}
        if expected and not (expected & called):
            labels.append("wrong_tool")
        elif expected & called:
            labels.append("wrong_args")
        else:
            labels.append("premature_end")
    if not score.outputs_ok:
        labels.append("missing_output")
        if _has_hallucinated_number(episode):
            labels.append("hallucinated_number")
    if not episode.transcript:
        labels.append("premature_end")
    return sorted(set(labels))


def score_episode(task: Task, episode: Episode) -> ScoreResult:
    """Score one episode against the task's ground truth."""
    db_match = db_hash(episode.final_db) == task.final_db_hash
    agent_text = episode.agent_text()
    missing = match_required_outputs(task.required_outputs, agent_text)
    outputs_ok = not missing

    forbidden = set(task.forbidden_actions)
    called = _called_names(episode)
    forbidden_called = sorted({name for name in called if name in forbidden})

    reward = int(db_match and outputs_ok and not forbidden_called)
    score = ScoreResult(
        task_id=task.id,
        reward=reward,
        db_match=db_match,
        outputs_ok=outputs_ok,
        forbidden_called=forbidden_called,
        missing_outputs=missing,
        failure_labels=[],
        detail={
            "tool_calls": called,
            "n_turns": len(episode.transcript),
            # Additive inside the existing free-form `detail` dict: the public
            # result-JSON top-level schema is unchanged. This lets the Phase 8
            # action-consistency metric compare names *and* normalised args.
            "tool_call_specs": [
                {"name": call.name, "args": call.args} for call in episode.tool_calls
            ],
        },
    )
    if episode.infra_fault_kind:
        score.detail["infra_fault_kind"] = episode.infra_fault_kind
    score.failure_labels = failure_taxonomy(episode, score)
    return score
