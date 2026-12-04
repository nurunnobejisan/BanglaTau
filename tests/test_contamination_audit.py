"""Tests for scripts/audit_contamination.py."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.audit_contamination import audit_contamination, audit_domain


def test_audit_domain_oracle_isomorphic_zero_delta() -> None:
    report = audit_domain("mfs", seed=7, limit=3)
    assert report["n_tasks"] == 3
    assert report["static_oracle_pass"] == 1.0
    assert report["perturbed_oracle_pass"] == 1.0
    assert report["contamination_delta"] == 0.0
    assert report["oracle_isomorphic_rate"] == 1.0
    assert report["canary_change_rate"] > 0.0


def test_audit_contamination_updates_web_data(tmp_path: Path) -> None:
    out = tmp_path / "banglatau-data.json"
    out.write_text(json.dumps({"taskset": {"version": "v5.0"}}), encoding="utf-8")
    report = audit_contamination(domains=["mfs"], seeds=[7], limit=2, out=out, update_web=True)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["taskset"]["version"] == "v5.0"  # preserved
    assert data["contamination"]["available"] is True
    assert data["contamination"]["contamination_delta"] == 0.0
    assert report["cost_usd"] == 0.0
