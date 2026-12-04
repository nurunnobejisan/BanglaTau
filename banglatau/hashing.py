"""Canonical JSON and database-state hashing.

The benchmark's ground truth is the *final database state*: an episode succeeds
only when the database the agent leaves behind hashes to the task's
``final_db_hash``.  The hash is ``sha256`` over a canonical JSON encoding:
UTF-8, sorted keys, no insignificant whitespace, so that key insertion order
and float formatting can never change the answer.

The default serialization is byte-for-byte stable with the v3.0 task files
(which are static ground truth).  Optional normalization is available for
generated artefacts: ``normalize_numbers`` folds integral floats into ints and
rounds fractions, while ``strip_volatile`` drops timestamps/UUIDs that must not
make two otherwise identical states hash differently.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

__all__ = ["canonical_json", "db_hash", "verify_hash"]

_VOLATILE_KEY_RE = re.compile(
    r"^(?:"
    r"created_at|updated_at|deleted_at|timestamp|signed_at|generated_at|"
    r"request_id|trace_id|span_id|correlation_id|run_id|session_id|uuid|nonce"
    r")$",
    re.IGNORECASE,
)


def _normalize_number(value: float, *, normalize_numbers: bool) -> int | float:
    if not math.isfinite(value):
        raise ValueError(f"non-finite number cannot be hashed: {value!r}")
    if value == 0.0:
        # Normalize negative zero without changing the representation of 1.0.
        return 0.0
    if normalize_numbers:
        if value.is_integer():
            return int(value)
        # BDT values are used with at most two decimals; ten digits removes
        # binary-float noise while keeping every meaningful difference.
        return round(value, 10)
    return value


def _normalize_value(
    obj: Any,
    *,
    normalize_numbers: bool,
    strip_volatile: bool,
    _seen: set[int],
) -> Any:
    """Recursively convert ``obj`` into a JSON-primitive-only tree."""
    if isinstance(obj, Mapping):
        ident = id(obj)
        if ident in _seen:  # pragma: no cover - defensive against cycles
            raise ValueError("cannot canonicalise a cyclic mapping")
        _seen.add(ident)
        out: dict[str, Any] = {}
        for key, value in obj.items():
            key_str = key if isinstance(key, str) else str(key)
            if strip_volatile and _VOLATILE_KEY_RE.match(key_str):
                continue
            out[key_str] = _normalize_value(
                value,
                normalize_numbers=normalize_numbers,
                strip_volatile=strip_volatile,
                _seen=_seen,
            )
        _seen.discard(ident)
        return out
    if isinstance(obj, (list, tuple)):
        ident = id(obj)
        if ident in _seen:  # pragma: no cover - defensive against cycles
            raise ValueError("cannot canonicalise a cyclic sequence")
        _seen.add(ident)
        result = [
            _normalize_value(
                value,
                normalize_numbers=normalize_numbers,
                strip_volatile=strip_volatile,
                _seen=_seen,
            )
            for value in obj
        ]
        _seen.discard(ident)
        return result
    if isinstance(obj, (set, frozenset)):
        # Sets have no stable iteration order; sort by their canonical form.
        return sorted(
            (
                _normalize_value(
                    value,
                    normalize_numbers=normalize_numbers,
                    strip_volatile=strip_volatile,
                    _seen=_seen,
                )
                for value in obj
            ),
            key=lambda value: json.dumps(value, sort_keys=True, ensure_ascii=False),
        )
    if isinstance(obj, Decimal):
        if not obj.is_finite():
            raise ValueError(f"non-finite decimal cannot be hashed: {obj!r}")
        if obj == obj.to_integral_value():
            return int(obj)
        return _normalize_number(float(obj), normalize_numbers=normalize_numbers)
    if isinstance(obj, float):
        return _normalize_number(obj, normalize_numbers=normalize_numbers)
    if isinstance(obj, (_dt.datetime, _dt.date, _dt.time)):
        return obj.isoformat()
    if isinstance(obj, (bytes, bytearray)):
        return bytes(obj).hex()
    return obj


def canonical_json(
    obj: Any,
    *,
    normalize_numbers: bool = False,
    strip_volatile: bool = False,
) -> str:
    """Serialize ``obj`` to canonical JSON (sorted keys, no whitespace, UTF-8).

    ``normalize_numbers`` treats ``1.0`` and ``1`` as the same state and rounds
    fractions; it is opt-in so the static v3.0 task hashes remain unchanged.
    ``strip_volatile`` removes timestamp/UUID bookkeeping fields that should
    not participate in state equality.
    """
    normalized = _normalize_value(
        obj,
        normalize_numbers=normalize_numbers,
        strip_volatile=strip_volatile,
        _seen=set(),
    )
    return json.dumps(
        normalized,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def db_hash(
    db: Any,
    *,
    normalize_numbers: bool = False,
    strip_volatile: bool = False,
) -> str:
    """Return ``sha256:<hex>`` for a database state."""
    payload = canonical_json(
        db,
        normalize_numbers=normalize_numbers,
        strip_volatile=strip_volatile,
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def verify_hash(
    db: Any,
    expected: str,
    *,
    normalize_numbers: bool = False,
    strip_volatile: bool = False,
) -> bool:
    """Check a database state against an expected ``sha256:...`` string."""
    if not isinstance(expected, str) or not expected.startswith("sha256:"):
        return False
    return (
        db_hash(
            db,
            normalize_numbers=normalize_numbers,
            strip_volatile=strip_volatile,
        )
        == expected
    )
