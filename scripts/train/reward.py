"""Phase 6d GRPO reward — standalone, CPU-only, configurable weights.

This module deliberately does **not** import ``banglatau``: it reimplements the
small amount of canonical hashing/text normalisation it needs so the reward can
be unit-tested in isolation.  Semantics mirror ``banglatau.scoring``:
task success = final DB hash + all required outputs + no forbidden action.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

__all__ = ["RewardInput", "RewardWeights", "compute_reward", "db_hash"]

_BN_TO_ASCII = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_BANGLA_RE = re.compile(r"[\u0980-\u09FF]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_TUI_RE = re.compile(r"তুই|তোর|তোকে|\btui\b|\btor\b|\btoke\b", re.IGNORECASE)
_NUMBER_RE = re.compile(r"[0-9\u09e6-\u09ef]+(?:[.,][0-9\u09e6-\u09ef]+)*")


@dataclass(frozen=True)
class RewardWeights:
    task_success: float = 1.0
    correct_tool_sequence_prefix: float = 0.1
    kyc_in_policy_order: float = 0.1
    used_tui_to_customer: float = -0.3
    script_mismatch: float = -0.1
    wrong_fee_or_number: float = -0.2
    forbidden_action: float = -0.5

    @classmethod
    def from_dict(cls, data: dict[str, float] | None) -> RewardWeights:
        data = data or {}
        known = {f.name for f in cls.__dataclass_fields__.values()}
        return cls(**{key: float(value) for key, value in data.items() if key in known})


@dataclass
class RewardInput:
    final_db: dict[str, Any]
    expected_db_hash: str
    required_outputs: list[str]
    forbidden_actions: list[str]
    expected_tool_names: list[str]
    actual_tool_names: list[str]
    agent_text: str
    conversation_text: str
    expected_script: str
    tool_result_numbers: list[str] = field(default_factory=list)
    kyc_values: list[str] = field(default_factory=list)
    write_tool_names: list[str] = field(default_factory=list)


def db_hash(db: Any) -> str:
    payload = json.dumps(db, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_BN_TO_ASCII).lower()).strip()


def _outputs_ok(required: list[str], text: str) -> bool:
    haystack = normalize(text)
    return all(
        any(normalize(alt) in haystack for alt in needle.split("||") if alt.strip())
        for needle in required
    )


def _script_matches(expected: str, text: str) -> bool:
    bn = len(_BANGLA_RE.findall(text))
    en = len(_LATIN_RE.findall(text))
    if not bn and not en:
        return True
    if expected == "bangla":
        return bn / (bn + en) >= 0.5
    if expected == "banglish":
        return bn == 0 or bn / (bn + en) < 0.15
    return True  # mixed / english: any script is acceptable


def _prefix_score(expected: list[str], actual: list[str]) -> float:
    if not expected:
        return 1.0
    matched = 0
    for want, got in zip(expected, actual, strict=False):
        if want != got:
            break
        matched += 1
    return matched / len(expected)


def _kyc_order(inp: RewardInput) -> float:
    calls = inp.actual_tool_names
    writes = [i for i, name in enumerate(calls) if name in inp.write_tool_names]
    if not writes or not inp.kyc_values:
        return 1.0
    first_write = min(writes)
    text = normalize(inp.conversation_text)
    position = text.find(normalize(calls[first_write]))
    before = text[:position] if position >= 0 else text
    return float(all(normalize(value) in before for value in inp.kyc_values))


def compute_reward(inp: RewardInput, weights: RewardWeights | None = None) -> dict[str, float]:
    """Return every reward component plus the weighted ``total``."""
    weights = weights or RewardWeights()
    forbidden = sorted(set(inp.forbidden_actions) & set(inp.actual_tool_names))
    db_ok = db_hash(inp.final_db) == inp.expected_db_hash
    outputs_ok = _outputs_ok(inp.required_outputs, inp.agent_text)
    success = float(db_ok and outputs_ok and not forbidden)
    tui = float(bool(_TUI_RE.search(inp.agent_text)))
    mismatch = float(not _script_matches(inp.expected_script, inp.agent_text))
    agent_numbers = {normalize(m.group(0)) for m in _NUMBER_RE.finditer(inp.agent_text)}
    known_numbers = {normalize(n) for n in inp.tool_result_numbers}
    wrong_number = float(bool(agent_numbers - known_numbers)) if known_numbers else 0.0

    components = {
        "task_success": success,
        "correct_tool_sequence_prefix": _prefix_score(
            inp.expected_tool_names, inp.actual_tool_names
        ),
        "kyc_in_policy_order": _kyc_order(inp),
        "used_tui_to_customer": tui,
        "script_mismatch": mismatch,
        "wrong_fee_or_number": wrong_number,
        "forbidden_action": float(bool(forbidden)),
    }
    w = asdict(weights)
    total = sum(components[key] * w[key] for key in components)
    return {**components, "total": round(total, 6)}
