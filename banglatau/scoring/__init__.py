"""Episode scoring: database state, required outputs, forbidden actions, dual-control, and C9 Policy-RAG citations.

The reward is the τ-bench-style conjunction::

    reward = db_match AND outputs_ok AND NOT forbidden_called AND citations_ok AND NOT stale_policy_violation

plus a failure taxonomy that names *why* an episode failed, which the paper
reports and the leaderboard shows as a breakdown.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from banglatau.hashing import joint_state_hash
from banglatau.realism.engine import address_form_of, detect_script
from banglatau.realism.lexicon import LEXICON
from banglatau.schema import Task

__all__ = [
    "MODEL_FAILURE_LABELS",
    "QUARANTINE_FAULT_LABELS",
    "Episode",
    "ScoreResult",
    "ToolCall",
    "_normalise",
    "canonicalize_banglish_tokens",
    "extract_cited_clauses",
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
        "stale_policy_violation",
        "missing_citation",
        "hallucinated_number",
        "hallucinated_fee",
        "missing_output",
        "premature_end",
        "language_mismatch",
        "wrong_language",
        "address_violation",
        "step_limit",
    }
)

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))

_GROUPED_NUMBER_RE = re.compile(
    r"(?<![\d,.])(?:\d{1,2}(?:,\d{2})+,\d{3}|\d{1,3}(?:,\d{3})+)(?!\d|,\d)"
)
_DECIMAL_RE = re.compile(r"(?<![\d.])(\d+)\.(\d+)(?!\.?\d)")

_CUR_SYMBOL = r"[\u09f2\u09f3]"
_CUR_ASCII = r"(?<![a-z])(?:tk\.?|bdt|taka|tka)(?![a-z])"
_CUR_BANGLA = "টাকা"
_CUR_PREFIX_RE = re.compile(rf"(?:{_CUR_SYMBOL}|{_CUR_ASCII})\s*(\d+(?:\.\d+)?)")
_CUR_SUFFIX_RE = re.compile(rf"(\d)\s*(?:{_CUR_SYMBOL}|{_CUR_ASCII}|{_CUR_BANGLA})")
_CUR_ANY_RE = re.compile(rf"{_CUR_SYMBOL}|{_CUR_ASCII}|{_CUR_BANGLA}")

_CLAUSE_ID_RE = re.compile(
    r"\b([A-Z]{2,8}-CIR-\d{4}-\d{2,4}(?:#[A-Za-z0-9_.-]+)?)\b", re.IGNORECASE
)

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


def extract_cited_clauses(text: str) -> list[str]:
    """Extract canonical circular/clause citations such as ``MFS-CIR-2026-04#C2``."""
    return sorted({m.group(1).upper() for m in _CLAUSE_ID_RE.finditer(text)})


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
    user_device_state: dict[str, Any] = field(default_factory=dict)
    expected_script: str | None = None
    hit_step_limit: bool = False
    budget_aborted: bool = False
    simulator_noncompliant: bool = False
    simulator_stall: bool = False
    infra_error: bool = False
    infra_fault_kind: str | None = None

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
    """Canonicalise text for required-output matching."""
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
    if not needle:
        return False
    pattern = re.escape(needle)
    if needle[0].isdigit():
        pattern = r"(?<!\d)(?<!\d\.)" + pattern
    if needle[-1].isdigit():
        pattern += r"(?!\d)(?!\.\d)"
    return re.search(pattern, haystack) is not None


def match_required_outputs(required: list[str], agent_text: str) -> list[str]:
    """Return the required outputs that are *missing* from ``agent_text``."""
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


_FEE_CONTEXT_RE = re.compile(
    r"(?:৳|tk\.?|bdt|taka|টাকা)\s*([\d][\d,]*(?:\.\d+)?)"
    r"|([\d][\d,]*(?:\.\d+)?)\s*(?:৳|tk\.?|bdt|taka|টাকা)",
    re.IGNORECASE,
)
_FEE_WORDS = ("fee", "charge", "penalty", "ফি", "চার্জ", "জরিমানা", "মাশুল")
_CLAUSE_SPLIT_RE = re.compile(r"[।.;!?\n]")
_ANY_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _fee_numbers(text: str) -> set[str]:
    """Currency-marked amounts that appear in a fee/charge clause."""
    out: set[str] = set()
    for clause in _CLAUSE_SPLIT_RE.split(_normalise(text)):
        if not any(w in clause for w in _FEE_WORDS):
            continue
        for left, right in _FEE_CONTEXT_RE.findall(clause):
            raw = left or right
            if raw:
                out.add(raw.replace(",", ""))
    return out


def _fee_clause_numbers(text: str) -> set[str]:
    """Permissive counterpart: any number in a fee clause (e.g. JSON ``late_fee: 50``)."""
    out: set[str] = set()
    for clause in _CLAUSE_SPLIT_RE.split(_normalise(text)):
        if any(w in clause for w in _FEE_WORDS):
            out.update(n.replace(",", "") for n in _ANY_NUM_RE.findall(clause))
    return out


def _has_hallucinated_fee(episode: Episode) -> bool:
    """Agent states a fee amount that no tool result, user turn, or task fact supports."""
    spoken = _fee_numbers(episode.agent_text())
    if not spoken:
        return False
    allowed_blob = " ".join(
        [
            _normalise(episode.user_text()),
            *(_normalise(str(c.result or "")) for c in episode.tool_calls),
            *(_normalise(str(c.args or "")) for c in episode.tool_calls),
            *(_normalise(o) for o in episode.task.required_outputs),
            _normalise(str(getattr(episode.task, "known_info", "") or "")),
        ]
    )
    allowed = _fee_numbers(allowed_blob) | _fee_clause_numbers(allowed_blob)
    return bool(spoken - allowed)


def _evaluate_c9_grounding(task: Task, episode: Episode) -> dict[str, Any]:
    """Evaluate C9 Policy-RAG citation accuracy, stale-policy violations, and retrieval P/R."""
    agent_text = episode.agent_text()
    cited = set(extract_cited_clauses(agent_text))
    # Also accept exact case-insensitive substring matches for required_clause_ids
    upper_text = agent_text.upper()
    req_clauses = [c.upper() for c in task.required_clause_ids]
    stale_clauses = [c.upper() for c in task.stale_clause_ids]

    missing_clauses = [c for c in req_clauses if c not in cited and c not in upper_text]
    stale_triggered = [c for c in stale_clauses if c in cited or c in upper_text]

    retrieved_docs: list[str] = []
    for call in episode.tool_calls:
        if call.name == "get_policy_doc":
            did = str((call.args or {}).get("doc_id") or "").upper()
            if did:
                retrieved_docs.append(did)
        elif call.name == "search_policy_kb" and isinstance(call.result, dict):
            for hit in call.result.get("hits") or []:
                if isinstance(hit, dict) and hit.get("doc_id"):
                    retrieved_docs.append(str(hit["doc_id"]).upper())

    ret_set = set(retrieved_docs)
    gold_docs = {d.upper() for d in task.required_doc_ids}
    if gold_docs:
        tp = len(ret_set & gold_docs)
        precision = round(tp / len(ret_set), 4) if ret_set else 0.0
        recall = round(tp / len(gold_docs), 4)
    else:
        precision = 1.0
        recall = 1.0

    return {
        "cited_clause_ids": sorted(cited),
        "missing_clause_ids": missing_clauses,
        "stale_policy_violation": bool(stale_triggered),
        "stale_clauses_cited": stale_triggered,
        "retrieved_doc_ids": sorted(ret_set),
        "retrieval_precision": precision,
        "retrieval_recall": recall,
        "citations_ok": not missing_clauses and not stale_triggered,
    }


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

    if score.detail.get("stale_policy_violation"):
        labels.append("stale_policy_violation")
    if score.detail.get("missing_clause_ids"):
        labels.append("missing_citation")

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
        if _has_hallucinated_fee(episode):
            labels.append("hallucinated_fee")
    if not episode.transcript:
        labels.append("premature_end")
    return sorted(set(labels))


def score_episode(task: Task, episode: Episode) -> ScoreResult:
    """Score one episode against the task's ground truth (single/dual-control + C9 RAG)."""
    use_joint = bool(task.initial_user_state or task.expected_user_actions)
    actual_hash = joint_state_hash(
        episode.final_db, episode.user_device_state if use_joint else None
    )
    db_match = actual_hash == task.final_db_hash
    agent_text = episode.agent_text()
    missing = match_required_outputs(task.required_outputs, agent_text)
    outputs_ok = not missing

    forbidden = set(task.forbidden_actions)
    called = _called_names(episode)
    forbidden_called = sorted({name for name in called if name in forbidden})

    has_c9 = bool(task.required_clause_ids or task.stale_clause_ids or task.required_doc_ids)
    c9_info = _evaluate_c9_grounding(task, episode) if has_c9 else None
    c9_ok = True if c9_info is None else bool(c9_info["citations_ok"])

    reward = int(db_match and outputs_ok and not forbidden_called and c9_ok)
    detail: dict[str, Any] = {
        "tool_calls": called,
        "n_turns": len(episode.transcript),
        "tool_call_specs": [{"name": call.name, "args": call.args} for call in episode.tool_calls],
    }
    if c9_info is not None:
        detail.update(c9_info)
        detail["c9_grounding"] = c9_info
    if episode.infra_fault_kind:
        detail["infra_fault_kind"] = episode.infra_fault_kind

    score = ScoreResult(
        task_id=task.id,
        reward=reward,
        db_match=db_match,
        outputs_ok=outputs_ok,
        forbidden_called=forbidden_called,
        missing_outputs=missing,
        failure_labels=[],
        detail=detail,
    )
    score.failure_labels = failure_taxonomy(episode, score)
    return score
