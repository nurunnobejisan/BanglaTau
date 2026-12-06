"""Tests for v4.0 Phase 2: Spoken Bangla Voice Pipeline (C8)."""

from __future__ import annotations

from pathlib import Path

from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle_all
from banglatau.tasksets import verify_taskset
from banglatau.voice import (
    NOISE_PROFILES,
    OfflineBanglaSTT,
    STTBackend,
    VoiceTurnPipeline,
    apply_acoustic_noise,
    compute_wer,
    generate_synthetic_wav,
    read_pcm16_wav,
)

ROOT = Path(__file__).resolve().parent.parent
VOICE_DOMAINS = ROOT / "eval" / "v4.0-voice" / "domains"


def test_wav_synthesis_and_acoustic_noise_deterministic() -> None:
    clean = generate_synthetic_wav("আমার ব্যালেন্স কত", duration_s=0.15)
    assert clean.startswith(b"RIFF")
    samples, rate = read_pcm16_wav(clean)
    assert rate == 16000
    assert len(samples) > 1000

    for prof in NOISE_PROFILES:
        noisy_a = apply_acoustic_noise(clean, profile=prof, snr_db=8.0, seed=42)  # type: ignore[arg-type]
        noisy_b = apply_acoustic_noise(clean, profile=prof, snr_db=8.0, seed=42)  # type: ignore[arg-type]
        assert noisy_a == noisy_b
        assert noisy_a != clean


def test_stt_backend_protocol_and_wer() -> None:
    stt = OfflineBanglaSTT(corruption_rate=0.5, seed=7)
    assert isinstance(stt, STTBackend)
    pipe = VoiceTurnPipeline(stt=stt, noise_profile="cng_rickshaw", snr_db=10.0)
    res = pipe.synthesize_and_transcribe("ভাই টাকা পাঠান প্লিজ", seed=1)
    assert res["stt_backend"] == "offline/asr-homophone-sim"
    assert isinstance(res["asr_transcript"], str) and res["asr_transcript"]
    assert 0.0 <= res["wer"] <= 1.0
    assert compute_wer("a b c", "a b c") == 0.0
    assert compute_wer("a b", "a x") == 0.5


def test_v4_voice_manifest_and_oracle_24_tasks() -> None:
    cond = get_condition("C8")
    assert cond.key == "voice-spoken-bangla"

    v = verify_taskset("v4.0-voice")
    assert v["ok"] is True
    assert v["total_tasks"] == 24

    rep = run_oracle_all(root=VOICE_DOMAINS)
    for results in rep.values():
        for r in results:
            assert r.ok, f"{r.task_id} failed: {r.error}"

    for dname in rep:
        dom = load_domain(dname, root=VOICE_DOMAINS)
        for t in dom.tasks:
            assert t.attachments[0].mime_type == "audio/wav"
            assert (ROOT / t.attachments[0].path).exists()
