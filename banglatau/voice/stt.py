"""Pluggable STT backend protocol + deterministic ASR homophone offline simulator."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from banglatau.realism.engine import ASR_HOMOPHONES

__all__ = [
    "OfflineBanglaSTT",
    "STTBackend",
    "WhisperLocalSTT",
    "compute_wer",
]


@runtime_checkable
class STTBackend(Protocol):
    """Speech-to-text adapter mapping WAV audio bytes/path to transcribed text."""

    backend_id: str

    def transcribe(self, wav_bytes: bytes, *, hint_text: str = "") -> str: ...


@dataclass
class OfflineBanglaSTT:
    """Deterministic offline ASR test double modeling real Bangla STT noise."""

    backend_id: str = "offline/asr-homophone-sim"
    corruption_rate: float = 0.25
    seed: int = 0

    def transcribe(self, wav_bytes: bytes, *, hint_text: str = "") -> str:
        text = hint_text.strip()
        if not text:
            digest = hashlib.sha256(wav_bytes).hexdigest()[:8]
            return f"অডিও বার্তা {digest}"
        rng = random.Random(f"{self.seed}:{len(wav_bytes)}:{text}")
        out = text
        for clean, noisy in ASR_HOMOPHONES:
            if clean in out and rng.random() < self.corruption_rate:
                out = out.replace(clean, noisy, 1)
        return out


@dataclass
class WhisperLocalSTT:
    """Optional local Whisper / faster-whisper adapter when installed."""

    model_name: str = "small"
    backend_id: str = "whisper-local"

    def transcribe(self, wav_bytes: bytes, *, hint_text: str = "") -> str:
        del hint_text
        try:
            import whisper
        except ImportError as exc:  # pragma: no cover - optional heavy dep
            raise RuntimeError(
                "Local Whisper backend requires `pip install openai-whisper` or use OfflineBanglaSTT."
            ) from exc
        import tempfile

        model = whisper.load_model(self.model_name)
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
            Path(tmp.name).write_bytes(wav_bytes)
            res: dict[str, Any] = model.transcribe(tmp.name, language="bn")
        return str(res.get("text", "")).strip()


def compute_wer(reference: str, hypothesis: str) -> float:
    """Standard Levenshtein word error rate between reference and ASR hypothesis."""
    ref = reference.split()
    hyp = hypothesis.split()
    if not ref:
        return 0.0 if not hyp else 1.0
    dp = list(range(len(hyp) + 1))
    for i, r_tok in enumerate(ref, start=1):
        prev = dp[0]
        dp[0] = i
        for j, h_tok in enumerate(hyp, start=1):
            cur = dp[j]
            cost = 0 if r_tok == h_tok else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = cur
    return round(dp[-1] / len(ref), 4)
