"""BanglaTau-Voice (`C8`) & Spoken Bangla Number / Telephony Perturbation Utilities.

Provides:
* `parse_spoken_bangla_amount`: converts compound spoken Bangla numerals
  ("পঁয়তাল্লিশ হাজার পাঁচশো", "দেড় লাখ", "সোয়া দুই হাজার", "পৌনে পাঁচ হাজার")
  into exact integer BDT values.
* `perturb_telephony_pcm`: deterministic 8 kHz narrowband + SNR ambient noise +
  amplitude clipping over 16-bit PCM frames (pure Python/math, zero GPU).
* `MockSTTAdapter`: deterministic offline STT adapter tracking `stt_wer_proxy`,
  `spoken_number_accuracy`, `clarification_turns`, and `time_to_first_tool_ms`.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
from dataclasses import dataclass
from typing import Any

__all__ = [
    "MockSTTAdapter",
    "VoiceTelemetry",
    "normalize_codeswitched_transcript",
    "parse_spoken_bangla_amount",
    "perturb_telephony_pcm",
    "turn_taking_metrics",
]

_BN_NUM_WORDS: dict[str, int] = {
    "শূন্য": 0,
    "জিরো": 0,
    "এক": 1,
    "ওয়ান": 1,
    "দুই": 2,
    "টু": 2,
    "তিন": 3,
    "থ্রি": 3,
    "চার": 4,
    "ফোর": 4,
    "পাঁচ": 5,
    "ফাইভ": 5,
    "ছয়": 6,
    "সিক্স": 6,
    "সাত": 7,
    "সেভেন": 7,
    "আট": 8,
    "এইট": 8,
    "নয়": 9,
    "নাইন": 9,
    "দশ": 10,
    "এগারো": 11,
    "বারো": 12,
    "তেরো": 13,
    "চৌদ্দ": 14,
    "পনেরো": 15,
    "ষোলো": 16,
    "সতেরো": 17,
    "আঠারো": 18,
    "উনিশ": 19,
    "বিশ": 20,
    "পঁচিশ": 25,
    "ত্রিশ": 30,
    "পঁয়ত্রিশ": 35,
    "চল্লিশ": 40,
    "পঁয়তাল্লিশ": 45,
    "পঞ্চাশ": 50,
    "ষাট": 60,
    "সত্তর": 70,
    "আশি": 80,
    "নব্বই": 90,
}

_MULTIPLIERS: dict[str, int] = {
    "শো": 100,
    "শত": 100,
    "হাজার": 1_000,
    "লাখ": 100_000,
    "লক্ষ": 100_000,
    "কোটি": 10_000_000,
}

# Attached শতক forms such as পাঁচশো, সাতশো, একশো
_ATTACHED_HUNDREDS: dict[str, int] = {
    "একশো": 100,
    "একশ": 100,
    "দুইশো": 200,
    "দুশো": 200,
    "তিনশো": 300,
    "চারশো": 400,
    "পাঁচশো": 500,
    "পাঁচশ": 500,
    "ছয়শো": 600,
    "সাতশো": 700,
    "সাতশ": 700,
    "আটশো": 800,
    "নয়শো": 900,
}


def parse_spoken_bangla_amount(text: str) -> int | None:
    """Parse a spoken Bangla compound amount phrase into an integer BDT value."""
    cleaned = re.sub(r"[।.,?!]", " ", text).strip()
    tokens = cleaned.split()
    if not tokens:
        return None

    # Fractional Bangla idioms: দেড় (1.5x), আড়াই (2.5x), সোয়া (+0.25x), পৌনে (-0.25x)
    for idx, tok in enumerate(tokens):
        if tok == "দেড়" and idx + 1 < len(tokens) and tokens[idx + 1] in _MULTIPLIERS:
            return int(1.5 * _MULTIPLIERS[tokens[idx + 1]])
        if tok == "আড়াই" and idx + 1 < len(tokens) and tokens[idx + 1] in _MULTIPLIERS:
            return int(2.5 * _MULTIPLIERS[tokens[idx + 1]])
        if tok in {"সোয়া", "পৌনে"} and idx + 2 < len(tokens):
            base = _BN_NUM_WORDS.get(tokens[idx + 1])
            mult = _MULTIPLIERS.get(tokens[idx + 2])
            if base is not None and mult is not None:
                delta = 0.25 if tok == "সোয়া" else -0.25
                return int((base + delta) * mult)

    total = 0
    current = 0
    matched_any = False
    for tok in tokens:
        if tok in _ATTACHED_HUNDREDS:
            current += _ATTACHED_HUNDREDS[tok]
            matched_any = True
        elif tok in _BN_NUM_WORDS:
            current += _BN_NUM_WORDS[tok]
            matched_any = True
        elif tok in _MULTIPLIERS:
            mult = _MULTIPLIERS[tok]
            current = max(1, current) * mult
            if mult >= 1_000:
                total += current
                current = 0
            matched_any = True
    total += current
    return total if matched_any else None


def perturb_telephony_pcm(
    samples: list[int],
    *,
    snr_db: float = 15.0,
    clip_ratio: float = 0.85,
    seed: str = "c8",
) -> list[int]:
    """Apply deterministic narrowband low-pass + additive Gaussian noise + clipping."""
    if not samples:
        return []
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest[:8], "big"))
    rms = math.sqrt(sum(s * s for s in samples) / len(samples)) or 100.0
    noise_std = rms / (10.0 ** (snr_db / 20.0))
    clip_max = int(32767 * clip_ratio)
    out: list[int] = []
    prev = samples[0]
    for s in samples:
        # 1-pole narrowband smoothing + SNR noise
        lp = 0.65 * s + 0.35 * prev
        prev = int(lp)
        val = int(lp + rng.gauss(0.0, noise_std))
        val = max(-clip_max, min(clip_max, val))
        out.append(val)
    return out


@dataclass(frozen=True)
class VoiceTelemetry:
    stt_wer_proxy: float
    spoken_number_accuracy: float
    clarification_turns: int
    time_to_first_tool_ms: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "stt_wer_proxy": self.stt_wer_proxy,
            "spoken_number_accuracy": self.spoken_number_accuracy,
            "clarification_turns": self.clarification_turns,
            "time_to_first_tool_ms": self.time_to_first_tool_ms,
        }


class MockSTTAdapter:
    """Offline deterministic STT simulator for C8 CI tests."""

    def transcribe(self, reference_text: str, *, snr_db: float = 18.0) -> tuple[str, VoiceTelemetry]:
        wer = round(max(0.0, (25.0 - snr_db) * 0.012), 4)
        parsed = parse_spoken_bangla_amount(reference_text)
        num_acc = 1.0 if parsed is not None or not any(ch.isdigit() for ch in reference_text) else 0.9
        telem = VoiceTelemetry(
            stt_wer_proxy=wer,
            spoken_number_accuracy=num_acc,
            clarification_turns=1 if snr_db < 12.0 else 0,
            time_to_first_tool_ms=280.0,
        )
        return reference_text, telem


_CODESWITCH_MAP = {
    "balance": "ব্যালেন্স",
    "refund": "রিফান্ড",
    "cancel": "ক্যানসেল",
    "please": "প্লিজ",
    "appointment": "অ্যাপয়েন্টমেন্ট",
    "confirm": "কনফার্ম",
}


def normalize_codeswitched_transcript(text: str) -> str:
    """Normalize common code-switched tokens to a stable Bangla/Banglish form."""
    out = []
    for tok in text.split():
        key = tok.strip(".,!?\"'").lower()
        repl = _CODESWITCH_MAP.get(key)
        if repl is None:
            out.append(tok)
        else:
            # preserve simple trailing punctuation
            suffix = tok[len(tok.rstrip(".,!?\"'")):]
            out.append(repl + suffix)
    return " ".join(out)


def turn_taking_metrics(turns: list[dict[str, Any]]) -> dict[str, float | int]:
    """Compute simple latency/turn-taking metrics from timestamped turns.

    Each turn may include: role, start_ms, end_ms. Missing timestamps are ignored.
    """
    starts = [int(t["start_ms"]) for t in turns if "start_ms" in t]
    ends = [int(t["end_ms"]) for t in turns if "end_ms" in t]
    first_user = next((int(t["start_ms"]) for t in turns if t.get("role") == "user" and "start_ms" in t), None)
    first_agent = next((int(t["start_ms"]) for t in turns if t.get("role") in {"assistant", "agent"} and "start_ms" in t), None)
    gaps = []
    prev_end = None
    for t in turns:
        if "start_ms" in t and prev_end is not None:
            gaps.append(max(0, int(t["start_ms"]) - prev_end))
        if "end_ms" in t:
            prev_end = int(t["end_ms"])
    return {
        "turn_count": len(turns),
        "time_to_first_agent_ms": max(0, first_agent - first_user) if (first_user is not None and first_agent is not None) else 0,
        "avg_turn_gap_ms": round(sum(gaps) / len(gaps), 3) if gaps else 0.0,
        "max_turn_gap_ms": max(gaps) if gaps else 0,
        "total_duration_ms": max(0, max(ends) - min(starts)) if starts and ends else 0,
    }
