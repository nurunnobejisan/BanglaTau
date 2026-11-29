"""Backfill ``meta.cmi`` into every ``domains/*/tasks.jsonl`` file.

Idempotent: preserves line order, key order, and compact UTF-8 JSON formatting
(``ensure_ascii=False``, ``separators=(",", ":")``).  Running a second time
produces zero diff.

Usage::

    python scripts/backfill_cmi.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.cmi import compute_cmi, load_cmi_config  # noqa: E402
from banglatau.paths import domains_dir  # noqa: E402
from banglatau.schema import Task  # noqa: E402


def backfill_domain(tasks_path: Path) -> tuple[int, bool]:
    """Backfill ``meta.cmi`` in one ``tasks.jsonl``. Returns ``(count, changed)``."""
    cfg = load_cmi_config()
    original = tasks_path.read_text(encoding="utf-8")
    out_lines: list[str] = []
    count = 0
    for raw_line in original.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        data = json.loads(stripped)
        task = Task.model_validate(data)
        stats = compute_cmi(task.user.instructions, field=cfg.default_field)
        meta = data.get("meta")
        if not isinstance(meta, dict):
            meta = {}
        meta["cmi"] = stats.model_dump()
        data["meta"] = meta
        out_lines.append(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        count += 1

    updated = "\n".join(out_lines) + ("\n" if out_lines else "")
    if updated == original:
        return count, False
    tasks_path.write_text(updated, encoding="utf-8")
    return count, True


def backfill_all(base: Path | None = None) -> dict[str, tuple[int, bool]]:
    """Backfill ``meta.cmi`` across all domains under ``base``."""
    root = base or domains_dir()
    summary: dict[str, tuple[int, bool]] = {}
    for domain_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        tasks_path = domain_dir / "tasks.jsonl"
        if tasks_path.exists():
            summary[domain_dir.name] = backfill_domain(tasks_path)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill meta.cmi into tasks.jsonl")
    parser.add_argument("--domains-dir", type=Path, default=None)
    args = parser.parse_args()
    summary = backfill_all(args.domains_dir)
    for domain, (count, changed) in summary.items():
        status = "updated" if changed else "unchanged"
        print(f"{domain}: {count} tasks ({status})")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
