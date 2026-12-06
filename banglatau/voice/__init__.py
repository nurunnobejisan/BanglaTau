"""Spoken Bangla voice pipeline & acoustic degradation (BanglaTau-Voice / C8)."""

from __future__ import annotations

from banglatau.voice.noise import (
    NOISE_PROFILES,
    apply_acoustic_noise,
    generate_synthetic_wav,
    read_pcm16_wav,
    write_pcm16_wav,
)
from banglatau.voice.pipeline import VoiceTurnPipeline
from banglatau.voice.stt import OfflineBanglaSTT, STTBackend, WhisperLocalSTT, compute_wer

__all__ = [
    "NOISE_PROFILES",
    "OfflineBanglaSTT",
    "STTBackend",
    "VoiceTurnPipeline",
    "WhisperLocalSTT",
    "apply_acoustic_noise",
    "compute_wer",
    "generate_synthetic_wav",
    "read_pcm16_wav",
    "write_pcm16_wav",
]
