"""Language conditions C0–C9 (core C0–C3 + extended surface/multimodal/RAG ablations).

Core ``v1.0`` conditions (``CORE_CONDITIONS = C0..C3``) remain byte-for-byte
identical so frozen ``v1.0`` fingerprints never drift.  Extended conditions
``C4``–``C9`` are opt-in for ``v2.0+`` suites:

======== =================== ======================== ====================
condition key                user dialogue            policy + tool schema
======== =================== ======================== ====================
C0        en                 English                  English + English
C1        bn-user            Bangla / mixed           English + English
C2        banglish-user      Banglish (high noise)    English + English
C3        bn-full            Bangla / mixed           Bangla + Bangla
C4        bn-tools-only      English                  English + Bangla
C5        code-switch-heavy  High-CMI Bangla+Banglish English + English
C6        asr-noisy-bangla   ASR-noisy Bangla speech  English + English
C7        vision-grounded    Bangla/Banglish + PNG    English + English
C8        voice-telephony    8kHz telephony speech    English + English
C9        policy-rag         Bangla/Banglish (no SOP) KB RAG + English
======== =================== ======================== ====================
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

__all__ = [
    "ALL_CONDITIONS",
    "CONDITIONS",
    "CORE_CONDITIONS",
    "EXTENDED_CONDITIONS",
    "Condition",
    "conditions_as_json",
    "get_condition",
    "list_conditions",
]


@dataclass(frozen=True)
class Condition:
    id: str
    key: str
    user_dialogue: str  # "english" | "bangla" | "banglish" | "mixed"
    user_scripts: tuple[str, ...]
    policy_lang: str  # "en" | "bn" | "rag"
    tool_desc_lang: str  # "en" | "bn"
    bn_user_noise: str | None = None
    surface_mode: str = "standard"  # "standard" | "code_switch_heavy" | "asr_noisy" | "vision" | "voice" | "policy_rag"

    @property
    def label_en(self) -> str:
        return {
            "C0": "C0 · English user",
            "C1": "C1 · Bangla user",
            "C2": "C2 · Banglish user (noisy)",
            "C3": "C3 · Full Bangla stack",
            "C4": "C4 · Bangla tool schemas only",
            "C5": "C5 · Heavy code-switching",
            "C6": "C6 · ASR-noisy Bangla",
            "C7": "C7 · Multimodal vision receipt/label",
            "C8": "C8 · Telephony voice",
            "C9": "C9 · Policy-RAG (no prompt SOP)",
        }[self.id]

    @property
    def label_bn(self) -> str:
        return {
            "C0": "C0 · ইংরেজি ব্যবহারকারী",
            "C1": "C1 · বাংলা ব্যবহারকারী",
            "C2": "C2 · বাংলিশ ব্যবহারকারী (হাই নয়েজ)",
            "C3": "C3 · পুরো বাংলা স্ট্যাক",
            "C4": "C4 · শুধু বাংলা টুল স্কিমা",
            "C5": "C5 · ঘন কোড-সুইচিং (বাংলা+ইংরেজি+বাংলিশ)",
            "C6": "C6 · এএসআর-নয়েজি কথ্য বাংলা",
            "C7": "C7 · মাল্টিমোডাল ভিশন (রসিদ/লেবেল)",
            "C8": "C8 · টেলিফোনি ভয়েস",
            "C9": "C9 · পলিসি-র‍্যাগ (সার্কুলার অনুসন্ধান)",
        }[self.id]


CORE_CONDITIONS: dict[str, Condition] = {
    "C0": Condition(
        id="C0",
        key="en",
        user_dialogue="english",
        user_scripts=("bangla", "banglish", "mixed"),  # overridden by runner for C0
        policy_lang="en",
        tool_desc_lang="en",
    ),
    "C1": Condition(
        id="C1",
        key="bn-user",
        user_dialogue="bangla",
        user_scripts=("bangla", "mixed"),
        policy_lang="en",
        tool_desc_lang="en",
    ),
    "C2": Condition(
        id="C2",
        key="banglish-user",
        user_dialogue="banglish",
        user_scripts=("banglish",),
        policy_lang="en",
        tool_desc_lang="en",
        bn_user_noise="high",
    ),
    "C3": Condition(
        id="C3",
        key="bn-full",
        user_dialogue="bangla",
        user_scripts=("bangla", "mixed"),
        policy_lang="bn",
        tool_desc_lang="bn",
    ),
}

EXTENDED_CONDITIONS: dict[str, Condition] = {
    "C4": Condition(
        id="C4",
        key="bn-tools-only",
        user_dialogue="english",
        user_scripts=("english",),
        policy_lang="en",
        tool_desc_lang="bn",
    ),
    "C5": Condition(
        id="C5",
        key="code-switch-heavy",
        user_dialogue="mixed",
        user_scripts=("mixed",),
        policy_lang="en",
        tool_desc_lang="en",
        bn_user_noise="high",
        surface_mode="code_switch_heavy",
    ),
    "C6": Condition(
        id="C6",
        key="asr-noisy-bangla",
        user_dialogue="bangla",
        user_scripts=("bangla", "mixed"),
        policy_lang="en",
        tool_desc_lang="en",
        bn_user_noise="high",
        surface_mode="asr_noisy",
    ),
    "C7": Condition(
        id="C7",
        key="vision-grounded",
        user_dialogue="mixed",
        user_scripts=("bangla", "banglish", "mixed"),
        policy_lang="en",
        tool_desc_lang="en",
        surface_mode="vision",
    ),
    "C8": Condition(
        id="C8",
        key="voice-telephony",
        user_dialogue="bangla",
        user_scripts=("bangla", "mixed"),
        policy_lang="en",
        tool_desc_lang="en",
        bn_user_noise="high",
        surface_mode="voice",
    ),
    "C9": Condition(
        id="C9",
        key="policy-rag",
        user_dialogue="mixed",
        user_scripts=("bangla", "banglish", "mixed"),
        policy_lang="rag",
        tool_desc_lang="en",
        surface_mode="policy_rag",
    ),
}

# CONDITIONS preserves the canonical 4 core conditions for backward-compatibility
# with v1.0 callers/tests; ALL_CONDITIONS exposes C0..C9.
CONDITIONS: dict[str, Condition] = dict(CORE_CONDITIONS)
ALL_CONDITIONS: dict[str, Condition] = {**CORE_CONDITIONS, **EXTENDED_CONDITIONS}

_ALIASES: dict[str, str] = {}
for _cond in ALL_CONDITIONS.values():
    _ALIASES[_cond.id.lower()] = _cond.id
    _ALIASES[_cond.key] = _cond.id
    _ALIASES[_cond.key.replace("-", "_")] = _cond.id
    _ALIASES[_cond.id] = _cond.id
_ALIASES["bn"] = "C1"
_ALIASES["banglish"] = "C2"
_ALIASES["full"] = "C3"
_ALIASES["english"] = "C0"
_ALIASES["bn-tools"] = "C4"
_ALIASES["codeswitch"] = "C5"
_ALIASES["asr"] = "C6"
_ALIASES["vision"] = "C7"
_ALIASES["voice"] = "C8"
_ALIASES["rag"] = "C9"


def get_condition(name: str) -> Condition:
    """Resolve any condition C0–C9 by id (``C4``), key (``bn-tools-only``) or alias."""
    # Check CONDITIONS first so monkeypatches in tests on CONDITIONS["C2"] take effect.
    norm = _ALIASES.get(name) or _ALIASES.get(name.lower())
    if norm is None:
        raise KeyError(
            f"unknown condition {name!r}; expected one of "
            + ", ".join(sorted(set(list(ALL_CONDITIONS) + list(_ALIASES))))
        )
    if norm in CONDITIONS:
        return CONDITIONS[norm]
    return ALL_CONDITIONS[norm]


def list_conditions(*, include_extended: bool = False) -> list[Condition]:
    """Return core C0–C3 by default, or C0–C9 when ``include_extended=True``."""
    if include_extended:
        return [CONDITIONS.get(cid, cond) for cid, cond in ALL_CONDITIONS.items()]
    return list(CONDITIONS.values())


def conditions_as_json(*, include_extended: bool = False) -> str:
    """Serialize the condition matrix."""
    items = list_conditions(include_extended=include_extended)
    payload: list[dict[str, Any]] = [
        {
            "id": c.id,
            "key": c.key,
            "user_dialogue": c.user_dialogue,
            "policy_lang": c.policy_lang,
            "tool_desc_lang": c.tool_desc_lang,
            **({"surface_mode": c.surface_mode} if c.surface_mode != "standard" else {}),
        }
        for c in items
    ]
    return json.dumps(payload, ensure_ascii=False, indent=2)
