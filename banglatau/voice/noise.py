"""Deterministic WAV audio synthesis & acoustic noise degradation (16kHz mono PCM)."""

from __future__ import annotations

import hashlib
import io
import math
import random
import struct
import wave
from pathlib import Path
from typing import Literal

__all__ = [
    "NOISE_PROFILES",
    "apply_acoustic_noise",
    "generate_synthetic_wav",
    "read_pcm16_wav",
    "write_pcm16_wav",
]

NoiseProfile = Literal["cng_rickshaw", "crowded_market", "gsm_drop"]
NOISE_PROFILES: tuple[str, ...] = ("cng_rickshaw", "crowded_market", "gsm_drop")


def write_pcm16_wav(samples: list[int], *, sample_rate: int = 16000) -> bytes:
    """Encode signed 16-bit mono PCM samples into RIFF/WAVE bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        clamped = [max(-32768, min(32767, int(s))) for s in samples]
        wf.writeframes(struct.pack(f"<{len(clamped)}h", *clamped))
    return buf.getvalue()


def read_pcm16_wav(data: bytes) -> tuple[list[int], int]:
    """Decode signed 16-bit mono PCM WAV bytes into ``(samples, sample_rate)``."""
    with wave.open(io.BytesIO(data), "rb") as wf:
        rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    samples = list(struct.unpack(f"<{len(raw) // 2}h", raw))
    return samples, rate


def generate_synthetic_wav(
    utterance: str,
    out_path: Path | None = None,
    *,
    sample_rate: int = 16000,
    duration_s: float = 0.8,
) -> bytes:
    """Synthesize a deterministic formant-modulated speech-like WAV from ``utterance``."""
    digest = hashlib.sha256(utterance.encode("utf-8")).digest()
    f0 = 115.0 + (digest[0] % 80)  # fundamental vocal pitch
    f1 = 420.0 + (digest[1] % 240)
    n_samples = max(800, int(sample_rate * duration_s))
    samples: list[int] = []
    for i in range(n_samples):
        t = i / sample_rate
        # Syllable amplitude envelope driven deterministically by utterance bytes
        env_idx = (i * len(digest)) // n_samples
        syllable_gate = 0.35 + 0.65 * (digest[env_idx] / 255.0)
        fade = min(1.0, i / 400.0, (n_samples - 1 - i) / 400.0)
        sig = (
            0.55 * math.sin(2.0 * math.pi * f0 * t)
            + 0.30 * math.sin(2.0 * math.pi * f1 * t)
            + 0.15 * math.sin(2.0 * math.pi * (f1 * 1.9) * t)
        )
        samples.append(int(12000 * syllable_gate * fade * sig))

    wav_bytes = write_pcm16_wav(samples, sample_rate=sample_rate)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(wav_bytes)
    return wav_bytes


def apply_acoustic_noise(
    wav_bytes: bytes,
    *,
    profile: NoiseProfile = "cng_rickshaw",
    snr_db: float = 10.0,
    codec_drop_rate: float = 0.02,
    clip_level: float = 1.0,
    seed: int = 0,
) -> bytes:
    """Add deterministic acoustic street/codec noise to a 16kHz PCM WAV buffer."""
    samples, rate = read_pcm16_wav(wav_bytes)
    if not samples:
        return wav_bytes

    rng = random.Random(f"{profile}:{snr_db}:{seed}")
    sig_rms = math.sqrt(sum(s * s for s in samples) / len(samples)) or 1.0
    noise_rms = sig_rms / (10.0 ** (snr_db / 20.0))

    noisy: list[int] = []
    frame_len = max(1, int(rate * 0.02))  # 20ms codec frame
    drop_this_frame = False
    for i, s in enumerate(samples):
        if i % frame_len == 0:
            drop_this_frame = codec_drop_rate > 0 and rng.random() < codec_drop_rate
        val = 0.0 if drop_this_frame else float(s)

        t = i / rate
        if profile == "cng_rickshaw":
            hum = 0.55 * math.sin(2.0 * math.pi * 88.0 * t)
            broad = rng.gauss(0.0, 0.85)
            n = noise_rms * (hum + broad)
        elif profile == "crowded_market":
            chatter = 0.5 * math.sin(2.0 * math.pi * 240.0 * t + rng.random())
            n = noise_rms * (chatter + rng.gauss(0.0, 0.9))
        else:  # gsm_drop
            n = noise_rms * rng.gauss(0.0, 0.7)

        mixed = val + n
        if 0.0 < clip_level < 1.0:
            ceiling = 32767 * clip_level
            mixed = max(-ceiling, min(ceiling, mixed))
        noisy.append(int(max(-32768, min(32767, mixed))))
    return write_pcm16_wav(noisy, sample_rate=rate)
