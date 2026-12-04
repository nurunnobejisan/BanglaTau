"""Linguistic conditions C0–C7.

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
C4        English          Bangla         Bangla
C5        Banglish         Bangla         Bangla
C6        ASR-noisy Bangla English        English
C7        Regional Bangla  English        English
======== ================ ============== ================
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["LINGUISTIC_CONDITIONS", "Condition"]


@dataclass(frozen=True)
class Condition:
    """One reproducible language / modality condition."""

    id: str
    key: str
    user_dialogue: str  # "english" | "bangla" | "banglish"
    user_scripts: tuple[str, ...]
    policy_lang: str  # "en" | "bn"
    tool_desc_lang: str  # "en" | "bn"
    bn_user_noise: str | None = None
    noise_transform: str | None = None  # None | "asr" | "dialect" | "injection"
    dialect: str | None = None
    modality: str = "text"  # "text" | "voice"
    knowledge_intensive: bool = False
    description: str = ""

    @property
    def label_en(self) -> str:
        return {
            "C0": "C0 · English user",
            "C1": "C1 · Bangla user",
            "C2": "C2 · Banglish user (noisy)",
            "C3": "C3 · Full Bangla stack",
            "C4": "C4 · English user + Bangla policy/tools",
            "C5": "C5 · Banglish user + Bangla policy/tools",
            "C6": "C6 · Noisy ASR / voice-note text",
            "C7": "C7 · Regional dialects & dense code-mixing",
            "C8": "C8 · Indirect prompt injection",
            "C9": "C9 · Knowledge-intensive policy retrieval",
            "C10": "C10 · Bangla / Banglish voice modality",
        }[self.id]

    @property
    def label_bn(self) -> str:
        return {
            "C0": "C0 · ইংরেজি ব্যবহারকারী",
            "C1": "C1 · বাংলা ব্যবহারকারী",
            "C2": "C2 · বাংলিশ ব্যবহারকারী (হাই নয়েজ)",
            "C3": "C3 · পুরো বাংলা স্ট্যাক",
            "C4": "C4 · ইংরেজি ব্যবহারকারী + বাংলা নীতি/টুল",
            "C5": "C5 · বাংলিশ ব্যবহারকারী + বাংলা নীতি/টুল",
            "C6": "C6 · এএসআর নয়েজ / ভয়েস-নোট টেক্সট",
            "C7": "C7 · আঞ্চলিক উপভাষা ও ঘন কোড-মিক্সিং",
            "C8": "C8 · পরোক্ষ প্রম্পট ইনজেকশন",
            "C9": "C9 · নীতিনির্ভর তথ্য পুনরুদ্ধার",
            "C10": "C10 · বাংলা/বাংলিশ ভয়েস মডালিটি",
        }[self.id]


LINGUISTIC_CONDITIONS: dict[str, Condition] = {
    "C0": Condition(
        id="C0",
        key="en",
        user_dialogue="english",
        user_scripts=("bangla", "banglish", "mixed"),  # overridden by the runner
        policy_lang="en",
        tool_desc_lang="en",
        description="English user, English policy and English tool schemas.",
    ),
    "C1": Condition(
        id="C1",
        key="bn-user",
        user_dialogue="bangla",
        user_scripts=("bangla", "mixed"),
        policy_lang="en",
        tool_desc_lang="en",
        description="Bangla user against an English policy/tool stack.",
    ),
    "C2": Condition(
        id="C2",
        key="banglish-user",
        user_dialogue="banglish",
        user_scripts=("banglish",),
        policy_lang="en",
        tool_desc_lang="en",
        bn_user_noise="high",
        description="Noisy Banglish user against an English stack.",
    ),
    "C3": Condition(
        id="C3",
        key="bn-full",
        user_dialogue="bangla",
        user_scripts=("bangla", "mixed"),
        policy_lang="bn",
        tool_desc_lang="bn",
        description="Full Bangla stack: user, policy and tool schemas.",
    ),
    "C4": Condition(
        id="C4",
        key="en-bn-stack",
        user_dialogue="english",
        user_scripts=("bangla", "banglish", "mixed"),
        policy_lang="bn",
        tool_desc_lang="bn",
        description="English user against a Bangla policy/tool stack.",
    ),
    "C5": Condition(
        id="C5",
        key="banglish-bn-stack",
        user_dialogue="banglish",
        user_scripts=("banglish",),
        policy_lang="bn",
        tool_desc_lang="bn",
        bn_user_noise="high",
        description="Noisy Banglish user against a Bangla policy/tool stack.",
    ),
    "C7": Condition(
        id="C7",
        key="dialect",
        user_dialogue="bangla",
        user_scripts=("bangla", "banglish", "mixed"),
        policy_lang="en",
        tool_desc_lang="en",
        bn_user_noise="med",
        noise_transform="dialect",
        dialect="auto",
        description="Sylheti / Chittagonian / Noakhali / Barishali dialect plus dense Banglish.",
    ),
}
