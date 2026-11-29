"""Tests for taskset manifest, dedupe, behavioural fingerprint, and determinism."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from banglatau.cli import main as cli_main
from banglatau.domains import list_domains
from banglatau.realism.engine import BanglaRealismEngine
from banglatau.realism.fingerprint import (
    condition_fingerprint,
    condition_fingerprint_sha256,
)
from banglatau.schema import Task, TaskUser, load_tasks
from banglatau.tasksets import find_duplicates, load_manifest, verify_taskset


def _make_task(tid: str, script: str, instructions: str, sid: str = "bank-s001") -> Task:
    return Task(
        id=tid,
        scenario_id=sid,
        domain="bank",
        user=TaskUser(
            persona="Test",
            address_form="apni",
            script=script,  # type: ignore[arg-type]
            noise="low",
            instructions=instructions,
        ),
        final_db_hash="sha256:" + "0" * 64,
    )


def test_find_duplicates_same_script_vs_cross_script() -> None:
    t1 = _make_task("bank-0001", "bangla", "Check   balance.")
    t2 = _make_task("bank-0002", "bangla", "check balance.")
    t3 = _make_task("bank-0003", "banglish", "check balance.")
    dups = find_duplicates({"bank": [t1, t2, t3]})
    assert len(dups) == 1
    assert dups[0].task_ids == ("bank-0001", "bank-0002")


def test_repo_has_zero_duplicates_and_balanced_cells() -> None:
    manifest = load_manifest("v1.0")
    by_dom = {d: load_tasks(d) for d in list_domains()}
    assert find_duplicates(by_dom) == []
    for dom, tasks in by_dom.items():
        assert len(tasks) == manifest["per_domain_counts"][dom]
        for script in manifest["conditions"]:
            cell = sum(1 for t in tasks if t.user.script == script)
            assert cell == manifest["per_cell_counts"][dom][script]
            assert cell == manifest["scenarios_per_domain"][dom]


def test_readme_counts_match_manifest() -> None:
    repo = Path(__file__).resolve().parent.parent
    manifest = load_manifest("v1.0")
    readme = (repo / "README.md").read_text(encoding="utf-8")
    total = manifest["total_tasks"]
    assert f"**{total}/{total}**" in readme
    per_dom = next(iter(manifest["per_domain_counts"].values()))
    per_scen = next(iter(manifest["scenarios_per_domain"].values()))
    n_conds = len(manifest["conditions"])
    assert f"{per_dom} per domain: {per_scen} paired scenarios × {n_conds} conditions" in readme


def test_verify_taskset_fails_on_incomplete_or_mismatched_scenario(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parent.parent
    dom_copy = tmp_path / "domains"
    shutil.copytree(repo / "domains", dom_copy)
    manifest = repo / "banglatau" / "tasksets" / "v1.0" / "manifest.json"

    p = dom_copy / "bank" / "tasks.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["user"]["address_form"] = "apni" if first["user"]["address_form"] != "apni" else "tui"
    lines[0] = json.dumps(first, ensure_ascii=False, separators=(",", ":"))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    res = verify_taskset("v1.0", manifest_file=manifest, dom_root=dom_copy)
    assert res["ok"] is False
    assert any("user.address_form differs" in e for e in res["errors"])


def test_verify_taskset_v1_passes() -> None:
    res = verify_taskset("v1.0")
    assert res["ok"] is True
    assert res["errors"] == []
    assert cli_main(["verify-taskset", "v1.0"]) == 0


def test_verify_taskset_fails_on_one_byte_edit(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parent.parent
    dom_copy = tmp_path / "domains"
    shutil.copytree(repo / "domains", dom_copy)
    manifest = repo / "banglatau" / "tasksets" / "v1.0" / "manifest.json"

    p = dom_copy / "bank" / "policy.en.md"
    p.write_bytes(p.read_bytes() + b" ")
    res = verify_taskset("v1.0", manifest_file=manifest, dom_root=dom_copy)
    assert res["ok"] is False
    assert any("hash mismatch" in e and "bank/policy.en.md" in e for e in res["errors"])


def test_verify_taskset_fails_on_crlf_and_gitattributes_enforces_lf(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parent.parent
    dom_copy = tmp_path / "domains"
    shutil.copytree(repo / "domains", dom_copy)
    manifest = repo / "banglatau" / "tasksets" / "v1.0" / "manifest.json"

    p = dom_copy / "bank" / "tasks.jsonl"
    raw = p.read_bytes()
    assert b"\r\n" not in raw
    p.write_bytes(raw.replace(b"\n", b"\r\n"))

    res = verify_taskset("v1.0", manifest_file=manifest, dom_root=dom_copy)
    assert res["ok"] is False
    assert any("hash mismatch" in e and "bank/tasks.jsonl" in e for e in res["errors"])

    gitattrs = (repo / ".gitattributes").read_text(encoding="utf-8")
    assert "eol=lf" in gitattrs


def test_verify_taskset_fails_on_missing_file(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parent.parent
    dom_copy = tmp_path / "domains"
    shutil.copytree(repo / "domains", dom_copy)
    manifest = repo / "banglatau" / "tasksets" / "v1.0" / "manifest.json"

    (dom_copy / "mfs" / "policy.bn.md").unlink()
    res = verify_taskset("v1.0", manifest_file=manifest, dom_root=dom_copy)
    assert res["ok"] is False
    assert any("missing file: domains/mfs/policy.bn.md" in e for e in res["errors"])


def test_condition_fingerprint_sensitive_to_prompt_change(monkeypatch: pytest.MonkeyPatch) -> None:
    fp_before = condition_fingerprint_sha256()
    assert fp_before.startswith("sha256:")
    fp_data = condition_fingerprint()
    assert len(fp_data["profile_constraints"]) == 36
    assert len(fp_data["simulator_prompts"]) == 36

    orig = BanglaRealismEngine.prompt_constraints

    def _tweaked(self: BanglaRealismEngine, profile: object) -> str:
        return orig(self, profile).replace("Bangla script", "Bengali script")  # type: ignore[arg-type]

    monkeypatch.setattr(BanglaRealismEngine, "prompt_constraints", _tweaked)
    res = verify_taskset("v1.0")
    assert res["ok"] is False
    assert any("condition_fingerprint_sha256 mismatch" in e for e in res["errors"])


def test_realism_deterministic_across_two_processes() -> None:
    script = (
        "import json; "
        "from banglatau.realism.engine import BanglaRealismEngine, RealismProfile; "
        "eng = BanglaRealismEngine(); "
        "prof = RealismProfile(script='banglish', address_form='tumi', noise='high', seed='bank-0004'); "
        "out = {'opening': eng.opening('balance', prof), 'noise': eng.add_noise('amar balance koto taka', 'high', seed='bank-0004')}; "
        "print(json.dumps(out, ensure_ascii=False))"
    )
    r1 = subprocess.check_output([sys.executable, "-c", script], text=True)
    r2 = subprocess.check_output([sys.executable, "-c", script], text=True)
    assert r1 == r2
    parsed = json.loads(r1)
    assert parsed["opening"]
    assert parsed["noise"]
