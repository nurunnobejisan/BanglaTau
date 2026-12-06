"""End-to-end spoken Bangla voice turn pipeline (audio -> noise -> STT/audio-LLM -> C8)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from banglatau.voice.noise import NoiseProfile, apply_acoustic_noise, generate_synthetic_wav
from banglatau.voice.stt import OfflineBanglaSTT, STTBackend, compute_wer

__all__ = ["VoiceTurnPipeline"]


@dataclass
class VoiceTurnPipeline:
    """Prepare noisy Bangla voice turns and decode them with a configured STT backend."""

    stt: STTBackend | None = None
    noise_profile: NoiseProfile = "cng_rickshaw"
    snr_db: float = 10.0
    codec_drop_rate: float = 0.02

    def synthesize_and_transcribe(
        self,
        reference_text: str,
        *,
        out_wav: Path | None = None,
        seed: int = 0,
    ) -> dict[str, Any]:
        clean_wav = generate_synthetic_wav(reference_text)
        noisy_wav = apply_acoustic_noise(
            clean_wav,
            profile=self.noise_profile,
            snr_db=self.snr_db,
            codec_drop_rate=self.codec_drop_rate,
            seed=seed,
        )
        if out_wav is not None:
            out_wav.parent.mkdir(parents=True, exist_ok=True)
            out_wav.write_bytes(noisy_wav)
        backend = self.stt or OfflineBanglaSTT(seed=seed)
        transcript = backend.transcribe(noisy_wav, hint_text=reference_text)
        return {
            "reference_text": reference_text,
            "asr_transcript": transcript,
            "wer": compute_wer(reference_text, transcript),
            "stt_backend": backend.backend_id,
            "noise_profile": self.noise_profile,
            "snr_db": self.snr_db,
            "wav_bytes": len(noisy_wav),
        }
