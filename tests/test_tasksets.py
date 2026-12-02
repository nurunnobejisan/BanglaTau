"""Tests for taskset manifest, dedupe, balance, behavioural fingerprint, and determinism."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from banglatau import runner as runner_mod
from banglatau.cli import main as cli_main
from banglatau.conditions import CONDITIONS, Condition
from banglatau.domains import list_domains
from banglatau.realism.engine import BanglaRealismEngine
from banglatau.realism.fingerprint import (
    condition_fingerprint,
    condition_fingerprint_sha256,
)
from banglatau.schema import ExpectedAction, Task, TaskUser, load_tasks
from banglatau.tasksets import find_duplicates, load_manifest, verify_taskset
from pydantic import ValidationError


def _make_task(
    tid: str,
    script: str,
    instructions: str,
    actions: list[ExpectedAction] | None = None,
) -> Task:
    return Task(
        id=tid,
        domain="bank",
        user=TaskUser(
            persona="Test",
            address_form="apni",
            script=script,  # type: ignore[arg-type]
            noise="low",
            instructions=instructions,
        ),
        expected_actions=actions or [],
        final_db_hash="sha256:" + "0" * 64,
    )


def test_task_schema_rejects_banglish_and_english_scripts() -> None:
    for bad in ("banglish", "english"):
        with pytest.raises(ValidationError):
            _make_task("bank-0001", bad, "Check balance.")


def test_find_duplicates_ignores_language_and_checks_actions() -> None:
    t1 = _make_task("bank-0001", "bangla", "Check   balance.")
    t2 = _make_task("bank-0002", "mixed", "check balance.")
    dups = find_duplicates({"bank": [t1, t2]})
    assert len(dups) == 1
    assert dups[0].reason == "instructions"
    assert dups[0].task_ids == ("bank-0001", "bank-0002")

    a = [ExpectedAction(tool="get_balance", args={"account_no": "A1001001"})]
    t3 = _make_task("bank-0003", "bangla", "First wording", actions=a)
    t4 = _make_task("bank-0004", "mixed", "Second wording", actions=a)
    dups_act = find_duplicates({"bank": [t3, t4]})
    assert len(dups_act) == 1
    assert dups_act[0].reason == "expected_actions"


def test_repo_has_zero_duplicates_and_balanced_splits() -> None:
    manifest = load_manifest("v2.0")
    by_dom = {d: load_tasks(d) for d in list_domains()}
    assert find_duplicates(by_dom) == []
    for dom, tasks in by_dom.items():
        assert len(tasks) == manifest["per_domain_counts"][dom]
        splits = manifest["per_domain_splits"][dom]
        for field_name, keys in (
            ("script", ("bangla", "mixed")),
            ("address_form", ("tui", "tumi", "apni")),
            ("noise", ("low", "med", "high")),
        ):
            vals = [splits[field_name][k] for k in keys]
            assert max(vals) - min(vals) <= 1


def test_readme_counts_match_manifest() -> None:
    repo = Path(__file__).resolve().parent.parent
    manifest = load_manifest("v2.0")
    readme = (repo / "README.md").read_text(encoding="utf-8")
    total = manifest["total_tasks"]
    assert f"**{total}/{total}**" in readme


def test_verify_taskset_v2_passes() -> None:
    res = verify_taskset("v2.0")
    assert res["ok"] is True
    assert res["errors"] == []
    assert cli_main(["verify-taskset", "v2.0"]) == 0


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


def test_condition_fingerprint_sensitive_to_prompt_and_condition_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fp_data = condition_fingerprint()
    assert len(fp_data["profile_constraints"]) == 36
    assert len(fp_data["simulator_prompts"]) == 36
    assert len(fp_data["condition_resolution"]) == 12
    assert len(fp_data["conditions_matrix"]) == 6

    # 1. Changing prompt constraint makes verify fail
    orig = BanglaRealismEngine.prompt_constraints

    def _tweaked(self: BanglaRealismEngine, profile: object) -> str:
        return orig(self, profile).replace("Bangla script", "Bengali script")  # type: ignore[arg-type]

    monkeypatch.setattr(BanglaRealismEngine, "prompt_constraints", _tweaked)
    res = verify_taskset("v2.0")
    assert res["ok"] is False
    assert any("condition_fingerprint_sha256 mismatch" in e for e in res["errors"])
    monkeypatch.undo()

    # 2. Changing C2's bn_user_noise makes verify fail
    orig_c2 = CONDITIONS["C2"]
    monkeypatch.setitem(
        CONDITIONS,
        "C2",
        Condition(
            id=orig_c2.id,
            key=orig_c2.key,
            user_dialogue=orig_c2.user_dialogue,
            user_scripts=orig_c2.user_scripts,
            policy_lang=orig_c2.policy_lang,
            tool_desc_lang=orig_c2.tool_desc_lang,
            bn_user_noise="med",
        ),
    )
    res_c2 = verify_taskset("v2.0")
    assert res_c2["ok"] is False
    assert any("condition_fingerprint_sha256 mismatch" in e for e in res_c2["errors"])
    monkeypatch.undo()

    # 3. Changing _profile_for mapping makes verify fail
    orig_pf = runner_mod._profile_for

    def _tweaked_pf(task: Task, cond: Condition) -> object:
        prof = orig_pf(task, cond)
        if cond.id == "C1" and task.user.script == "mixed":
            return type(prof)(
                script="bangla",
                address_form=prof.address_form,
                noise=prof.noise,
                seed=prof.seed,
            )
        return prof

    monkeypatch.setattr("banglatau.realism.fingerprint._profile_for", _tweaked_pf)
    res_pf = verify_taskset("v2.0")
    assert res_pf["ok"] is False
    assert any("condition_fingerprint_sha256 mismatch" in e for e in res_pf["errors"])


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
    assert condition_fingerprint_sha256().startswith("sha256:")
