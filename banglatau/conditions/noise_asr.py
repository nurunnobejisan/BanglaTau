"""C7: noisy ASR / voice-note text condition."""

from __future__ import annotations

from banglatau.conditions.linguistic import Condition

__all__ = ["ASR_CONDITION"]

ASR_CONDITION = Condition(
    id="C7",
    key="asr-noisy",
    user_dialogue="bangla",
    user_scripts=("bangla", "banglish", "mixed"),
    policy_lang="en",
    tool_desc_lang="en",
    bn_user_noise="med",
    noise_transform="asr",
    description="ASR phonetic drift, dropped matras and missing punctuation; entity IDs remain intact.",
)
