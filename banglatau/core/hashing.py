"""Canonical database hashing plus deterministic trajectory signing.

This module is a compatibility facade over :mod:`banglatau.hashing`.  v3.0
tasks keep byte-for-byte identical hashes; v3.5/v4.0 trajectory signatures add
a canonical SHA-256 digest over the fields that define an evaluation result.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from banglatau.hashing import canonical_json, db_hash, verify_hash

__all__ = [
    "canonical_json",
    "db_hash",
    "sign_trajectory",
    "trajectory_payload",
    "verify_hash",
    "verify_trajectory",
]


def _normalise_tool_call(call: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only semantically meaningful tool-call fields."""
    return {
        "name": str(call.get("name") or call.get("tool") or ""),
        "args": call.get("args") or {},
        "error": call.get("error"),
        "result": call.get("result"),
        "before_hash": call.get("before_hash"),
        "after_hash": call.get("after_hash"),
    }


def trajectory_payload(
    *,
    benchmark_version: str,
    task_ids: Iterable[str],
    tool_calls: Sequence[Mapping[str, Any]],
    final_db_hashes: Iterable[str],
    condition: str | None = None,
    agent_model: str | None = None,
) -> dict[str, Any]:
    """Build the canonical, order-stable payload that gets signed."""
    return {
        "benchmark_version": benchmark_version,
        "task_ids": sorted(str(t) for t in task_ids),
        "condition": condition,
        "agent_model": agent_model,
        "tool_calls": [_normalise_tool_call(c) for c in tool_calls],
        "final_db_hashes": sorted(str(h) for h in final_db_hashes),
    }


def sign_trajectory(
    *,
    benchmark_version: str,
    task_ids: Iterable[str],
    tool_calls: Sequence[Mapping[str, Any]],
    final_db_hashes: Iterable[str],
    condition: str | None = None,
    agent_model: str | None = None,
) -> str:
    """Return ``sha256:<hex>`` over the canonical trajectory payload.

    The digest is deterministic across processes and platforms: NFC-normalised
    Unicode, sorted keys, no insignificant whitespace, and sorted task/state
    identifiers.  ``signed_at`` timestamps are deliberately excluded.
    """
    payload = trajectory_payload(
        benchmark_version=benchmark_version,
        task_ids=task_ids,
        tool_calls=tool_calls,
        final_db_hashes=final_db_hashes,
        condition=condition,
        agent_model=agent_model,
    )
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def verify_trajectory(
    signature: str,
    *,
    benchmark_version: str,
    task_ids: Iterable[str],
    tool_calls: Sequence[Mapping[str, Any]],
    final_db_hashes: Iterable[str],
    condition: str | None = None,
    agent_model: str | None = None,
) -> bool:
    """Verify a signature produced by :func:`sign_trajectory`."""
    if not isinstance(signature, str) or not signature.startswith("sha256:"):
        return False
    expected = sign_trajectory(
        benchmark_version=benchmark_version,
        task_ids=task_ids,
        tool_calls=tool_calls,
        final_db_hashes=final_db_hashes,
        condition=condition,
        agent_model=agent_model,
    )
    return expected == signature
