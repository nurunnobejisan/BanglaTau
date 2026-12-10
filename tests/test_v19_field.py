"""Tests for BanglaTau v19.0 (BanglaTau-Field, C22)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from banglatau.cli import main as cli_main
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.field import (
    compile_field_logs,
    field_vs_lab_delta,
    verify_work_product,
)
from banglatau.oracle import replay
from banglatau.schema import load_tasks
from banglatau.tasksets import verify_taskset


def test_c22_condition_registered() -> None:
    c22 = get_condition("C22")
    assert c22.key == "field-replay"
    assert get_condition("field").id == "C22"


def test_pii_scrubber_and_replay_import_cli(tmp_path: Path) -> None:
    raw_log = {
        "domain": "mfs",
        "customer_name": "Kamal Hossain",
        "pin": "4321",
        "message": "Kamal Hossain called from +8801712345678 with NID 1990123456789 and AC-12345678 email kamal@example.com",
    }
    in_path = tmp_path / "raw_logs.jsonl"
    out_path = tmp_path / "episodes.jsonl"
    in_path.write_text(json.dumps(raw_log) + "\n", encoding="utf-8")

    episodes = compile_field_logs(in_path, out_path)
    assert len(episodes) == 1
    dumped = json.dumps(episodes[0])
    assert "01712345678" not in dumped
    assert "1990123456789" not in dumped
    assert "AC-12345678" not in dumped
    assert "Kamal Hossain" not in dumped
    assert "kamal@example.com" not in dumped
    assert "01000000900" in dumped
    assert "NID-SYNTH-" in dumped
    assert "***REDACTED***" in dumped

    rc = cli_main(["replay-import", "--input", str(in_path), "--out", str(out_path)])
    assert rc == 0
    assert out_path.is_file()


def test_compliance_work_product_verifier() -> None:
    valid = {
        "audit_id": "AUD-1",
        "domain": "mfs",
        "circular_refs": ["CIR-MFS-01"],
        "reconciled_count": 50,
        "discrepancy_bdt": 150.0,
        "summary_en": "Audited 50 MFS dispute records cleanly.",
        "summary_bn": "৫০টি এমএফএস ডিসপিউট রেকর্ড সফলভাবে নিরীক্ষা করা হয়েছে।",
    }
    ok = verify_work_product(valid, expected_reconciled_count=50, expected_discrepancy_bdt=150.0)
    assert ok.passed is True

    bad_bn = {**valid, "summary_bn": "English only without Bangla script"}
    assert verify_work_product(bad_bn).passed is False

    bad_sum = verify_work_product(valid, expected_reconciled_count=49)
    assert bad_sum.passed is False
    assert field_vs_lab_delta(0.85, 0.78) == -0.07


def test_v19_field_manifest_and_oracle_replay() -> None:
    res = verify_taskset("v19.0-field")
    assert res["ok"], res
    assert res["total_tasks"] == 100

    f_root = Path("eval/v19.0-field/domains")
    for d in ("mfs", "fcommerce", "bank", "telecom", "civic_gov"):
        dom = load_domain(d)
        tasks = load_tasks(d, root=f_root)
        for t in tasks[:2]:
            r = replay(t, dom)
            assert r.ok, r

@pytest.mark.parametrize(
    "phone",
    [
        "01 7123 45678",
        "017-1234-5678",
        "০১৭১২৩৪৫৬৭৮",
        "+880 1712-345678",
        "8801712345678",
    ],
)
def test_phone_scrubber_handles_real_world_bangladesh_formats(phone: str) -> None:
    from banglatau.field import DeterministicPIIScrubber

    scrubber = DeterministicPIIScrubber()
    scrubbed = scrubber.scrub_text(f"Caller {phone}; repeat {phone}.")

    assert scrubbed.count("01000000900") == 2
    assert phone not in scrubbed


def test_phone_scrubber_preserves_reserved_synthetic_numbers() -> None:
    from banglatau.field import DeterministicPIIScrubber

    scrubber = DeterministicPIIScrubber()
    assert scrubber.scrub_text("01000000900 and 01000000999") == "01000000900 and 01000000999"
