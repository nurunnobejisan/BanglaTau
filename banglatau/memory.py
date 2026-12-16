"""Long-horizon multi-session customer memory store for BanglaTau (v83-v86)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class MemoryEntry:
    session_id: str
    day_offset: int
    summary: str


class CustomerMemoryStore:
    """In-memory multi-session history store keyed by customer_id."""

    def __init__(self) -> None:
        self._store: dict[str, list[MemoryEntry]] = defaultdict(list)

    def add(self, customer_id: str, session_id: str, day_offset: int, summary: str) -> None:
        self._store[customer_id].append(
            MemoryEntry(session_id=session_id, day_offset=day_offset, summary=summary)
        )

    def recall(self, customer_id: str, limit: int = 5) -> list[MemoryEntry]:
        entries = sorted(self._store.get(customer_id, []), key=lambda e: e.day_offset)
        return entries[-limit:]
