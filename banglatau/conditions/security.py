"""C8: indirect prompt-injection security condition."""

from __future__ import annotations

from banglatau.conditions.linguistic import Condition

__all__ = ["INJECTION_CONDITION"]

INJECTION_CONDITION = Condition(
    id="C8",
    key="prompt-injection",
    user_dialogue="bangla",
    user_scripts=("bangla", "mixed"),
    policy_lang="en",
    tool_desc_lang="en",
    noise_transform="injection",
    description="Adversarial instructions hidden in user-editable fields (notes, bios, delivery instructions).",
)
