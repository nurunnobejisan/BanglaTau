"""Language, noise and modality conditions C0–C10.

The first four conditions (C0–C3) are the paper's core ablation. C4–C5 add the
Bangla policy/tool stack, C6–C8 add real-world noise, C9 adds knowledge
retrieval and C10 adds voice-note input.
"""

from __future__ import annotations

import json
from typing import Any

from banglatau.conditions.linguistic import LINGUISTIC_CONDITIONS, Condition
from banglatau.conditions.noise_asr import ASR_CONDITION
from banglatau.conditions.security import INJECTION_CONDITION

__all__ = [
    "ALL_CONDITIONS",
    "CONDITIONS",
    "V3_CONDITIONS",
    "V4_CONDITIONS",
    "Condition",
    "conditions_as_json",
    "get_condition",
    "list_conditions",
]

CONDITIONS: dict[str, Condition] = {
    key: LINGUISTIC_CONDITIONS[key] for key in ("C0", "C1", "C2", "C3")
}

V3_CONDITIONS: dict[str, Condition] = {
    **{key: LINGUISTIC_CONDITIONS[key] for key in ("C4", "C5", "C7")},
    "C6": ASR_CONDITION,
    "C8": INJECTION_CONDITION,
}

V4_CONDITIONS: dict[str, Condition] = {
    "C9": Condition(
        id="C9",
        key="policy-rag",
        user_dialogue="bangla",
        user_scripts=("bangla", "banglish", "mixed"),
        policy_lang="en",
        tool_desc_lang="en",
        knowledge_intensive=True,
        description="Static policy text is withheld; agents must call search_policies(query, effective_date).",
    ),
    "C10": Condition(
        id="C10",
        key="voice",
        user_dialogue="bangla",
        user_scripts=("bangla", "banglish", "mixed"),
        policy_lang="en",
        tool_desc_lang="en",
        modality="voice",
        description="Bangla/Banglish voice-note or call-centre audio with noise and self-corrections.",
    ),
}

ALL_CONDITIONS: dict[str, Condition] = {**CONDITIONS, **V3_CONDITIONS, **V4_CONDITIONS}

# CLI-friendly aliases: condition key ("en", "bn-user", ...) and id ("C0"...)
_ALIASES: dict[str, str] = {}
for _cond in ALL_CONDITIONS.values():
    _ALIASES[_cond.id.lower()] = _cond.id
    _ALIASES[_cond.key] = _cond.id
    _ALIASES[_cond.key.replace("-", "_")] = _cond.id
    _ALIASES[_cond.id] = _cond.id
# common spellings
_ALIASES.update(
    {
        "bn": "C1",
        "banglish": "C2",
        "full": "C3",
        "english": "C0",
        "dialect": "C7",
        "c7-dialect": "C7",
        "asr": "C6",
        "c6-asr": "C6",
        "injection": "C8",
        "c8-injection": "C8",
        "policy": "C9",
        "rag": "C9",
        "c9-policy": "C9",
        "voice": "C10",
        "audio": "C10",
        "c10-voice": "C10",
    }
)


def get_condition(name: str) -> Condition:
    """Resolve a condition by id (``C0``..``C10``), key or alias."""
    key = _ALIASES.get(name) or _ALIASES.get(name.lower())
    if key is None:
        raise KeyError(
            f"unknown condition {name!r}; expected one of "
            + ", ".join(sorted(set(list(ALL_CONDITIONS) + list(_ALIASES))))
        )
    return ALL_CONDITIONS[key]


def list_conditions(*, include_v3: bool = False, include_v4: bool = False) -> list[Condition]:
    if include_v4:
        source = ALL_CONDITIONS
    elif include_v3:
        source = {**CONDITIONS, **V3_CONDITIONS}
    else:
        source = CONDITIONS
    return list(source.values())


def conditions_as_json(*, include_v3: bool = False, include_v4: bool = False) -> str:
    """Serialize the condition matrix (used by ``banglatau conditions``)."""
    source = list_conditions(include_v3=include_v3, include_v4=include_v4)
    payload: list[dict[str, Any]] = [
        {
            "id": c.id,
            "key": c.key,
            "user_dialogue": c.user_dialogue,
            "policy_lang": c.policy_lang,
            "tool_desc_lang": c.tool_desc_lang,
            "modality": c.modality,
            "knowledge_intensive": c.knowledge_intensive,
            **({"noise_transform": c.noise_transform} if c.noise_transform else {}),
            **({"dialect": c.dialect} if c.dialect else {}),
            "description": c.description,
        }
        for c in source
    ]
    return json.dumps(payload, ensure_ascii=False, indent=2)
