"""CPU-testable SFT data logic: assistant mask, mix and CMI curriculum."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol


class TokenizerLike(Protocol):
    """Minimal interface needed to build the assistant-token mask."""

    def apply_chat_template(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tokenize: bool = True,
        add_generation_prompt: bool = False,
    ) -> list[int] | str: ...


def assistant_token_mask(
    tokenizer: TokenizerLike,
    messages: Sequence[dict[str, Any]],
    tools: Sequence[dict[str, Any]] | None = None,
) -> list[int]:
    """Return a 0/1 label per token: 1 only for assistant turns.

    Loss is therefore computed on assistant text **and tool-call tokens**, and
    never on system, user or tool-result tokens.  Tool-call tokens are part of
    the assistant message, so they are included by construction.
    """
    labels: list[int] = []
    previous: list[int] = []
    tool_list = list(tools or [])
    for index, message in enumerate(messages):
        rendered = tokenizer.apply_chat_template(
            list(messages[:index + 1]),
            tools=tool_list,
            tokenize=True,
            add_generation_prompt=False,
        )
        ids = list(rendered) if not isinstance(rendered, str) else [ord(c) for c in rendered]
        if len(ids) <= len(previous):
            # A template that does not grow monotonically: mark no tokens for
            # this turn rather than risk mislabelling user/system tokens.
            start = len(ids)
        else:
            start = len(previous)
        labels.extend([1 if message.get("role") == "assistant" else 0] * (len(ids) - start))
        previous = ids
    return labels


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_mix(
    banglatau_rows: Sequence[dict[str, Any]],
    *,
    general_bangla: Sequence[dict[str, Any]] = (),
    general_tools: Sequence[dict[str, Any]] = (),
    weights: dict[str, float] | None = None,
    max_samples: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Mix BanglaTau SFT with optional general data.

    Returns the mixed rows and a record of actual counts/provenance. Missing
    general data is *not* fabricated: it is reported as zero with a reason.
    """
    weights = weights or {"banglatau": 1.0, "general_bangla": 0.0, "general_tools": 0.0}
    total_weight = sum(max(0.0, float(v)) for v in weights.values())
    if total_weight <= 0:
        raise ValueError("data mix weights must sum to a positive number")
    target = len(banglatau_rows) if max_samples is None else min(max_samples, len(banglatau_rows))
    pools = {
        "banglatau": list(banglatau_rows),
        "general_bangla": list(general_bangla),
        "general_tools": list(general_tools),
    }
    shares = {
        name: max(0.0, float(weights.get(name, 0.0))) / total_weight
        for name in pools
    }
    general_n = {
        name: int(target * shares[name])
        for name in ("general_bangla", "general_tools")
    }
    requested = {
        "banglatau": target - sum(general_n.values()),
        **general_n,
    }
    mixed: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for name, pool in pools.items():
        n = requested[name]
        chosen = pool[:n]
        for row in chosen:
            tagged = dict(row)
            tagged["source"] = name
            mixed.append(tagged)
        counts[name] = len(chosen)
        if n > len(pool):
            counts[f"{name}_shortfall"] = n - len(pool)
    record = {
        "weights": weights,
        "counts": counts,
        "total": len(mixed),
        "notes": "Missing general datasets are recorded as shortfalls, never fabricated.",
    }
    return mixed, record


def order_by_cmi(
    rows: Sequence[dict[str, Any]], *, ascending: bool = True
) -> list[dict[str, Any]]:
    """Deterministically order samples by runtime CMI for curriculum learning."""
    def key(row: dict[str, Any]) -> tuple[float, str]:
        cmi = row.get("cmi") or {}
        return (float(cmi.get("cmi", 0.0)), str(row.get("task_id", "")))

    return sorted(rows, key=key, reverse=not ascending)


def group_paired_conditions(
    rows: Sequence[dict[str, Any]],
    *,
    enabled: bool,
    conditions: tuple[str, ...] = ("C0", "C1", "C2", "C3"),
) -> list[dict[str, Any]]:
    """Keep all C0–C3 variants of a train task adjacent for the same batch.

    With a batch size that is a multiple of four, each task's paired samples
    land in one batch. Disabled by default so existing ablations are unchanged.
    """
    if not enabled:
        return list(rows)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    others: list[dict[str, Any]] = []
    for row in rows:
        condition = row.get("condition")
        if condition in conditions:
            groups[str(row.get("task_id", ""))].append(row)
        else:
            others.append(row)
    ordered: list[dict[str, Any]] = []
    for task_id in sorted(groups):
        ordered.extend(
            sorted(groups[task_id], key=lambda row: conditions.index(row["condition"]))
        )
    ordered.extend(others)
    return ordered


def make_batches(rows: Sequence[dict[str, Any]], batch_size: int) -> list[list[dict[str, Any]]]:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    return [list(rows[i:i + batch_size]) for i in range(0, len(rows), batch_size)]
