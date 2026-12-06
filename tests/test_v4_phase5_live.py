"""Tests for v4.0 Phase 5: Anti-Contamination Live Split Generator."""

from __future__ import annotations

import json
from pathlib import Path

from banglatau.cli import main
from banglatau.domains import load_domain
from banglatau.live import generate_live_split, verify_live_split


def test_live_generator_distinct_seeds_and_oracle(tmp_path: Path) -> None:
    out_root = tmp_path / "live"
    r1 = generate_live_split("2026-Q4", out_root, count_per_domain=6)
    r2 = generate_live_split("2027-Q1", out_root, count_per_domain=6)
    assert r1["total_tasks"] == 12
    assert r2["total_tasks"] == 12

    v1 = verify_live_split(out_root / "2026-Q4")
    v2 = verify_live_split(out_root / "2027-Q1")
    assert v1["ok"] is True
    assert v2["ok"] is True

    # Ensure different seeds generate distinct final_db_hashes & entity phone/names
    m1 = load_domain("mfs", root=out_root / "2026-Q4" / "domains").tasks
    m2 = load_domain("mfs", root=out_root / "2027-Q1" / "domains").tasks
    assert m1[0].final_db_hash != m2[0].final_db_hash
    assert m1[0].user.known_info != m2[0].user.known_info

    # Static frozen v1.0 entity phones (010000001xx) do not collide with live phones (010000012xx)
    v1_mfs = load_domain("mfs").tasks
    v1_phones = {t.user.known_info.get("phone") for t in v1_mfs if t.user.known_info.get("phone")}
    live_phones = {t.user.known_info.get("phone") for t in m1}
    assert live_phones.isdisjoint(v1_phones)


def test_cli_generate_and_verify_live(tmp_path: Path, capsys: object) -> None:
    rc_gen = main(["generate-live", "--seed", "2026-Q4", "--out", str(tmp_path), "--count", "6"])
    assert rc_gen == 0
    rc_ver = main(["verify-live", "--dir", str(tmp_path / "2026-Q4")])
    assert rc_ver == 0
    assert json.loads((tmp_path / "2026-Q4" / "manifest.json").read_text())["live_seed"] == "2026-Q4"
