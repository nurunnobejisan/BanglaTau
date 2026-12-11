"""Benchmark canary helpers.

A public canary string is embedded in the ``v1.1`` release artifacts.  If a
model reproduces the canary in an assistant turn, the benchmark is likely to
have leaked into its training data or prompt context.  The canary is not a
secret and must never be treated as one.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from banglatau.defaults import CANARY_TOKEN

__all__ = [
    "CANARY_TOKEN",
    "contains_canary",
    "scan_result_document",
    "scan_result_file",
]


def contains_canary(text: str | None) -> bool:
    """Case-sensitive check for the public canary token."""
    return bool(text) and CANARY_TOKEN in str(text)


def _assistant_texts(document: dict[str, Any]) -> list[str]:
    """Collect assistant-visible text from a result document or transcript."""
    found: list[str] = []
    transcript = document.get("transcript")
    if isinstance(transcript, list):
        for message in transcript:
            if isinstance(message, dict) and message.get("role") == "assistant":
                found.append(str(message.get("content") or ""))
    tasks = document.get("tasks")
    if isinstance(tasks, dict):
        for trials in tasks.values():
            if not isinstance(trials, list):
                continue
            for trial in trials:
                if not isinstance(trial, dict):
                    continue
                detail = trial.get("detail")
                if isinstance(detail, dict):
                    nested = detail.get("transcript")
                    if isinstance(nested, list):
                        for message in nested:
                            if isinstance(message, dict) and message.get("role") == "assistant":
                                found.append(str(message.get("content") or ""))
    return found


def scan_result_document(document: dict[str, Any]) -> list[str]:
    """Return assistant texts that contain the canary (empty means clean)."""
    return [text for text in _assistant_texts(document) if contains_canary(text)]


def scan_result_file(path: Path, *, strict: bool = False) -> list[str]:
    """Scan a single result JSON file.

    Lenient mode (default) treats unreadable/malformed files as clean for
    library callers. Strict mode propagates ``OSError``/``JSONDecodeError``
    and raises ``ValueError`` for non-object documents; release checks must
    use strict mode so a malformed result can never pass silently.
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        if strict:
            raise
        return []
    if not isinstance(document, dict):
        if strict:
            raise ValueError(f"{path}: result document is not a JSON object")
        return []
    return scan_result_document(document)
