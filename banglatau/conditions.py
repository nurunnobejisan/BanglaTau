"""Language conditions C0–C5 (the paper's core ablation + extensions).

Each condition fixes three things: the language of the *user dialogue*, the
language of the *policy document + DB text* given to the agent, and the language
of the *tool schema descriptions*.

 ======== ================ ============== ================
 condition user dialogue    policy + DB    tool schemas
 ======== ================ ============== ================
 C0        English          English        English
 C1        Bangla           English        English
 C2        Banglish (noisy) English        English
 C3        Bangla / mixed   Bangla         Bangla
 C4        Bangla           Bangla         English
 C5        English          Bangla         Bangla
 ======== ================ ============== ================
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

__all__ = ["CONDITIONS", "Condition", "get_condition", "list_conditions"]


@dataclass(frozen=True)
class Condition:
    id: str
    key: str
    user_dialogue: str  # "english" | "bangla" | "banglish"
    user_scripts: tuple[str, ...]  # scripts allowed for the simulated user
    policy_lang: str  # "en" | "bn"
    tool_desc_lang: str  # "en" | "bn"
    bn_user_noise: str | None = None  # noise default for the banglish condition

    @property
    def label_en(self) -> str:
        return {
            "C0": "C0 · English user",
            "C1": "C1 · Bangla user",
            "C2": "C2 · Banglish user (noisy)",
            "C3": "C3 · Full Bangla stack",
            "C4": "C4 · Bangla user (Bangla policy)",
            "C5": "C5 · English user (Bangla policy)",
        }[self.id]

    @property
    def label_bn(self) -> str:
        return {
            "C0": "C0 · ইংরেজি ব্যবহারকারী",
            "C1": "C1 · বাংলা ব্যবহারকারী",
            "C2": "C2 · বাংলিশ ব্যবহারকারী (হাই নয়েজ)",
            "C3": "C3 · পুরো বাংলা স্ট্যাক",
            "C4": "C4 · বাংলা ব্যবহারকারী (বাংলা নীতি)",
            "C5": "C5 · ইংরেজি ব্যবহারকারী (বাংলা নীতি)",
        }[self.id]


CONDITIONS: dict[str, Condition] = {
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
    "C4": Condition(
        id="C4",
        key="bn-bn-en",
        user_dialogue="bangla",
        user_scripts=("bangla", "mixed"),
        policy_lang="bn",
        tool_desc_lang="en",
    ),
    "C5": Condition(
        id="C5",
        key="en-bn-bn",
        user_dialogue="english",
        user_scripts=("bangla", "mixed"),
        policy_lang="bn",
        tool_desc_lang="bn",
    ),
}

# CLI-friendly aliases: condition key ("en", "bn-user", ...) and id ("C0"...)
_ALIASES: dict[str, str] = {}
for _cond in CONDITIONS.values():
    _ALIASES[_cond.id.lower()] = _cond.id
    _ALIASES[_cond.key] = _cond.id
    _ALIASES[_cond.key.replace("-", "_")] = _cond.id
    _ALIASES[_cond.id] = _cond.id
# common spellings
_ALIASES["bn"] = "C1"
_ALIASES["banglish"] = "C2"
_ALIASES["full"] = "C3"
_ALIASES["english"] = "C0"
_ALIASES["c4"] = "C4"
_ALIASES["c5"] = "C5"


def get_condition(name: str) -> Condition:
    """Resolve a condition by id (``C0``), key (``banglish-user``) or alias."""
    key = _ALIASES.get(name) or _ALIASES.get(name.lower())
    if key is None:
        raise KeyError(
            f"unknown condition {name!r}; expected one of "
            + ", ".join(sorted(set(list(CONDITIONS) + list(_ALIASES))))
        )
    return CONDITIONS[key]


def list_conditions() -> list[Condition]:
    return list(CONDITIONS.values())


def conditions_as_json() -> str:
    """Serialize the condition matrix (used by ``banglatau conditions``)."""
    payload: list[dict[str, Any]] = [
        {
            "id": c.id,
            "key": c.key,
            "user_dialogue": c.user_dialogue,
            "policy_lang": c.policy_lang,
            "tool_desc_lang": c.tool_desc_lang,
        }
        for c in CONDITIONS.values()
    ]
    return json.dumps(payload, ensure_ascii=False, indent=2)