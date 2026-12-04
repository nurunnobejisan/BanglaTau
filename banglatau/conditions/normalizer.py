"""Normalizer integration for conditions.

The canonical implementation lives in :mod:`banglatau.normalizer`; this module
exists so condition-specific pre-processing has a stable import path and can be
extended without touching the core normalizer.
"""

from __future__ import annotations

from banglatau.normalizer import (
    is_banglish_normalizer_installed,
    normalize_banglish_text,
    normalizer_backend,
)

__all__ = [
    "is_banglish_normalizer_installed",
    "normalize_banglish_text",
    "normalizer_backend",
]
