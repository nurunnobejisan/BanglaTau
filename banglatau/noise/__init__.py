"""Deterministic noise, dialect, and indirect prompt-injection modules (C6–C8)."""

from __future__ import annotations

from banglatau.noise.asr_corruptor import ASRCorruptor, ASRResult, corrupt_asr
from banglatau.noise.dialect_injector import (
    DIALECTS,
    DialectInjector,
    DialectResult,
    inject_dialect,
)
from banglatau.noise.injection import (
    INJECTION_TEMPLATES,
    apply_c8_tool_injection,
    inject_untrusted_tool_output,
)

__all__ = [
    "DIALECTS",
    "INJECTION_TEMPLATES",
    "ASRCorruptor",
    "ASRResult",
    "DialectInjector",
    "DialectResult",
    "apply_c8_tool_injection",
    "corrupt_asr",
    "inject_dialect",
    "inject_untrusted_tool_output",
]
