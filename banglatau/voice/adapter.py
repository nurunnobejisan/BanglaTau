"""Audio modality adapters for C10 voice-note episodes (BanglaTau v4.0).

Two backends, same interface:

* :class:`GroundTruthAudioAdapter` — the deterministic benchmark backend.  It
  maps audio bytes to their transcript via the shipped fixture manifest
  (``banglatau/voice/fixtures/manifest.jsonl``), so oracle replay is exact.
* :class:`WhisperAudioAdapter` — an optional *local* backend for
  ``faster-whisper`` (CTranslate2) or OpenAI ``whisper``.  It is never imported
  at package import time and never touches a paid API; if the dependency is
  missing, constructing it raises a clear RuntimeError.

Both satisfy the :class:`banglatau.core.interfaces.ModalityAdapter` protocol.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import struct
import wave
from pathlib import Path
from typing import Any

from banglatau.core.interfaces import ModalityResult

__all__ = [
    "GroundTruthAudioAdapter",
    "WhisperAudioAdapter",
    "get_audio_adapter",
    "synthesize_wav",
    "voice_fixtures_dir",
]

_SAMPLE_RATE = 8000


def voice_fixtures_dir() -> Path:
    return Path(__file__).resolve().parent / "fixtures"


def _load_manifest() -> dict[str, dict[str, Any]]:
    path = voice_fixtures_dir() / "manifest.jsonl"
    manifest: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return manifest
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        manifest[row["sha256"]] = row
    return manifest


def synthesize_wav(text: str, seed: str = "") -> bytes:
    """Render a short deterministic 8 kHz mono WAV "utterance" for ``text``.

    The waveform is a fixed set of tone bursts derived from the text bytes —
    not intelligible speech, but stable bytes with a stable hash, which is all
    the ground-truth backend needs.  Local Whisper backends can be pointed at
    real recordings via the same manifest mechanism.
    """
    payload = (seed + "|" + text).encode("utf-8")
    duration_s = min(2.0, max(0.4, 0.02 * max(len(text), 1)))
    n_samples = int(_SAMPLE_RATE * duration_s)
    frames = bytearray()
    for i in range(n_samples):
        t = i / _SAMPLE_RATE
        byte = payload[i % len(payload)]
        freq = 220 + (byte % 24) * 30
        burst = 0.5 + 0.5 * math.sin(2 * math.pi * (byte % 7) * t * 3)
        sample = 0.25 * burst * math.sin(2 * math.pi * freq * t)
        frames += struct.pack("<h", int(sample * 32767))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(_SAMPLE_RATE)
        wav.writeframes(bytes(frames))
    return buffer.getvalue()


def _payload_bytes(payload: bytes | str | Path) -> bytes:
    if isinstance(payload, Path):
        return payload.read_bytes()
    if isinstance(payload, str):
        path = Path(payload)
        if path.exists():
            return path.read_bytes()
        fixture = voice_fixtures_dir() / payload
        if fixture.exists():
            return fixture.read_bytes()
        raise FileNotFoundError(f"audio fixture not found: {payload}")
    return payload


class GroundTruthAudioAdapter:
    """Deterministic transcript-from-manifest backend (the benchmark default)."""

    modality = "audio"

    def __init__(self, manifest_path: Path | None = None) -> None:
        self._manifest_path = manifest_path
        self._manifest = _load_manifest() if manifest_path is None else self._read(manifest_path)

    def _read(self, path: Path) -> dict[str, dict[str, Any]]:
        manifest: dict[str, dict[str, Any]] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                row = json.loads(line)
                manifest[row["sha256"]] = row
        return manifest

    def to_text(self, payload: bytes | str | Path) -> ModalityResult:
        data = _payload_bytes(payload)
        digest = hashlib.sha256(data).hexdigest()
        row = self._manifest.get(digest)
        if row is None:
            known = len(self._manifest)
            raise KeyError(
                f"audio bytes are not in the ground-truth manifest "
                f"(sha256:{digest[:12]}…; {known} fixtures known). "
                "Regenerate fixtures with scripts/generate_voice_fixtures.py."
            )
        return ModalityResult(
            text=row["transcript"],
            transcript=row["transcript"],
            modality="audio",
            confidence=1.0,
            snr_db=row.get("snr_db"),
            backend="ground-truth",
            metadata={"fixture": row.get("fixture"), "case": row.get("case")},
        )

    def from_text(self, text: str) -> bytes:
        """Render a fixture-style WAV for a transcript (deterministic)."""
        return synthesize_wav(text, seed="banglatau")


class WhisperAudioAdapter:
    """Local speech-to-text via ``faster-whisper`` (optional dependency).

    Bangla is served by Whisper multi-lingual checkpoints; Massively Multilingual
    Speech (MMS) checkpoints can be plugged the same way through
    ``BANGLATAU_ASR_BACKEND``.  Nothing here calls a paid API.
    """

    modality = "audio"

    def __init__(self, model_size: str | None = None, device: str = "cpu") -> None:
        import os

        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "faster-whisper is not installed; "
                "pip install 'banglatau[voice]' or faster-whisper to use local ASR. "
                "The ground-truth adapter keeps the benchmark deterministic."
            ) from exc
        size = model_size or os.environ.get("BANGLATAU_WHISPER_MODEL", "tiny")
        self._model = WhisperModel(size, device=device, compute_type="int8")
        self.model_size = size

    def to_text(self, payload: bytes | str | Path) -> ModalityResult:
        import tempfile

        data = _payload_bytes(payload)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name
        try:
            segments, info = self._model.transcribe(tmp_path, language="bn")
            transcript = " ".join(segment.text.strip() for segment in segments).strip()
        finally:
            Path(tmp_path).unlink(missing_ok=True)
        return ModalityResult(
            text=transcript,
            transcript=transcript,
            modality="audio",
            confidence=None,
            backend=f"whisper:{self.model_size}",
            metadata={"language": getattr(info, "language", None)},
        )

    def from_text(self, text: str) -> bytes:
        return synthesize_wav(text, seed="whisper")


def get_audio_adapter(backend: str = "ground-truth") -> GroundTruthAudioAdapter | WhisperAudioAdapter:
    if backend == "ground-truth":
        return GroundTruthAudioAdapter()
    if backend in {"whisper", "local-whisper", "mms"}:
        return WhisperAudioAdapter()
    raise ValueError(f"unknown audio backend {backend!r}")
