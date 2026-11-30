"""CPU-only logic for Phase 5 DPO pair construction.

Chosen trajectories come from gold SFT exports (or Phase 4 accepted samples).
Rejected trajectories are either Phase 4 failures or deterministic programmatic
corruptions of the chosen trajectory.  Every corruption is rule-based and can
be verified without a GPU.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Iterable
from typing import Any

from banglatau.realism.engine import bangla_digits

PAIR_TYPES: tuple[str, ...] = (
    "ask_pin_otp",
    "privacy_leak",
    "hallucinated_number",
    "skipped_kyc",
    "reordered_kyc",
    "used_tui",
    "wrong_script",
    "early_end",
    "wrong_tool",
    "wrong_args",
)

_DIGITS = re.compile(r"[\u09e6-\u09ef0-9]+")

# Failure-taxonomy labels from Phase 4 mapped to DPO pair types.
_LABEL_TO_TYPE: dict[str, str] = {
    "address_violation": "used_tui",
    "wrong_language": "wrong_script",
    "missing_output": "early_end",
    "premature_end": "early_end",
    "wrong_tool": "wrong_tool",
    "wrong_args": "wrong_args",
    "policy_violation": "privacy_leak",
}


def _final(messages: list[dict[str, Any]]) -> int:
    for idx in range(len(messages) - 1, -1, -1):
        if messages[idx].get("role") == "assistant":
            return idx
    return -1


def _ask_pin_otp(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    idx = _final(out["messages"])
    out["messages"].insert(
        max(0, idx),
        {"role": "assistant", "content": "Please tell me your PIN and the one-time code now."},
    )
    return out


def _privacy_leak(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    idx = _final(out["messages"])
    out["messages"][idx]["content"] += " Another customer's balance is 888888."
    return out


def _hallucinated_number(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    idx = _final(out["messages"])
    text = str(out["messages"][idx].get("content") or "")
    match = _DIGITS.search(text)
    if match:
        candidate = str(int(match.group(0)) + 1)
        if any("\u09e6" <= ch <= "\u09ef" for ch in match.group(0)):
            candidate = bangla_digits(candidate)
        text = text[: match.start()] + candidate + text[match.end() :]
    else:
        text += " 77777"
    out["messages"][idx]["content"] = text
    return out


def _remove_kyc(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    messages = out["messages"]
    if len(messages) > 3 and messages[1].get("role") == "assistant":
        del messages[1:3]
    return out


def _reorder_kyc(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    messages = out["messages"]
    if len(messages) > 3 and messages[1].get("role") == "assistant":
        messages[1], messages[2] = messages[2], messages[1]
    return out


def _used_tui(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    idx = _final(out["messages"])
    out["messages"][idx]["content"] = "তুই একটা নম্বর দিলে আমি কাজটা করে দিব।"
    return out


def _wrong_script(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    idx = _final(out["messages"])
    condition = out.get("condition", "")
    replacement = (
        "আপনার অনুরোধ সম্পন্ন; সব তথ্য নিচে আছে।"
        if condition == "C0"
        else "Done. Everything is verified and correct."
    )
    out["messages"][idx]["content"] = replacement
    return out


def _early_end(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    idx = _final(out["messages"])
    if idx >= 0:
        del out["messages"][idx]
    return out


def _wrong_tool(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    names = [name for name in out.get("tool_names", []) if name]
    for message in out["messages"]:
        for call in message.get("tool_calls") or []:
            candidate = next((name for name in names if name != call["name"]), "unknown_tool")
            call["name"] = candidate
            return out
    out["messages"].insert(
        _final(out["messages"]),
        {
            "role": "assistant",
            "content": "Done.",
            "tool_calls": [{"name": "unknown_tool", "args": {}}],
        },
    )
    return out


def _wrong_args(sample: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(sample)
    for message in out["messages"]:
        for call in message.get("tool_calls") or []:
            if call.get("args"):
                key = sorted(call["args"])[0]
                value = call["args"][key]
                if isinstance(value, int):
                    call["args"][key] = value + 1
                elif isinstance(value, str) and _DIGITS.search(value):
                    match = _DIGITS.search(value)
                    call["args"][key] = value[: match.start()] + "0" + value[match.end() :]
                else:
                    call["args"][key] = str(value) + "_wrong"
                return out
    return out


CORRUPTIONS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "ask_pin_otp": _ask_pin_otp,
    "privacy_leak": _privacy_leak,
    "hallucinated_number": _hallucinated_number,
    "skipped_kyc": _remove_kyc,
    "reordered_kyc": _reorder_kyc,
    "used_tui": _used_tui,
    "wrong_script": _wrong_script,
    "early_end": _early_end,
    "wrong_tool": _wrong_tool,
    "wrong_args": _wrong_args,
}


def pair_type_for(index: int, types: tuple[str, ...] = PAIR_TYPES) -> str:
    """Deterministic round-robin over corruption types (balanced by design)."""
    return types[index % len(types)]


def type_from_failure(labels: Iterable[str]) -> str | None:
    for label in labels:
        if label in _LABEL_TO_TYPE:
            return _LABEL_TO_TYPE[label]
    return None


def make_pair(
    chosen: dict[str, Any],
    pair_type: str,
    *,
    rejected: dict[str, Any] | None = None,
    source: str = "corruption",
) -> dict[str, Any]:
    """Build one preference pair for the same task and condition."""
    rejected = rejected if rejected is not None else CORRUPTIONS[pair_type](chosen)
    return {
        "task_id": chosen["task_id"],
        "domain": chosen["domain"],
        "condition": chosen["condition"],
        "pair_type": pair_type,
        "source": source,
        "address_form": chosen.get("address_form", ""),
        "script": chosen.get("script", ""),
        "trap": bool(chosen.get("trap", False)),
        "cmi": chosen.get("cmi", {}),
        "system": chosen.get("system", ""),
        "tool_names": chosen.get("tool_names", []),
        "tools_lang": chosen.get("tools_lang", "en"),
        "chosen": chosen["messages"],
        "rejected": rejected["messages"],
    }


def build_pairs(
    samples: Iterable[dict[str, Any]],
    *,
    failures: Iterable[dict[str, Any]] = (),
    accepted: Iterable[dict[str, Any]] = (),
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Build one balanced pair per gold sample, preferring real Phase 4 failures."""
    accepted_by_key = {
        (str(row.get("task_id")), str(row.get("condition"))): row for row in accepted
    }
    failures_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in failures:
        key = (str(row.get("task_id")), str(row.get("condition")))
        failures_by_key.setdefault(key, []).append(row)

    pairs: list[dict[str, Any]] = []
    stats: dict[str, int] = dict.fromkeys(PAIR_TYPES, 0)
    stats["from_phase4"] = 0
    for index, sample in enumerate(samples):
        key = (str(sample["task_id"]), str(sample["condition"]))
        chosen = accepted_by_key.get(key, sample)
        pair_type = pair_type_for(index)
        rejected = None
        source = "corruption"
        for failure in failures_by_key.get(key, []):
            label_type = type_from_failure(failure.get("failure_labels") or [])
            if label_type:
                pair_type, rejected, source = label_type, failure, "phase4"
                break
        if rejected is None and pair_type not in CORRUPTIONS:
            pair_type = "wrong_args"
        pair = make_pair(chosen, pair_type, rejected=rejected, source=source)
        pairs.append(pair)
        stats[pair_type] += 1
        if source == "phase4":
            stats["from_phase4"] += 1
    return pairs, stats
