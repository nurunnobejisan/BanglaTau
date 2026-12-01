"""Tests for the fictional-brand blocklist guard (issue #18)."""

from __future__ import annotations

from pathlib import Path

from scripts.check_blocklist import BLOCKED, main, scan_paths


def test_real_domains_and_train_pass_blocklist() -> None:
    assert len(BLOCKED) == 19
    assert scan_paths() == []
    assert main() == 0


def test_scan_paths_flags_blocked_brand_and_ignores_allowed_ids(tmp_path: Path) -> None:
    sample = tmp_path / "tasks.jsonl"
    sample.write_text(
        '{"user": {"instructions": "Check bKash balance"}, "method": "shaplapay"}\n',
        encoding="utf-8",
    )
    findings = scan_paths((tmp_path,))
    assert len(findings) == 1
    assert "bKash" in findings[0]
