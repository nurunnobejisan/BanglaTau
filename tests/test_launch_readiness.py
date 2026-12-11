"""Tests for the launch-readiness hardening and evidence kit."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from banglatau.canary import CANARY_TOKEN, scan_result_document
from banglatau.defaults import DEFAULT_BUDGET_USD, DEFAULT_USER_MODEL
from banglatau.meta import AgentBuilderEvaluator
from banglatau.runner import RunConfig, resolve_user_model
from banglatau.sandbox import HostExecutionDisabled
from banglatau.terminal_env import TerminalSandbox
from scripts.build_human_sample import build as build_human_sample
from scripts.score_human_annotations import score as score_annotations


def test_launch_defaults_are_explicit() -> None:
    assert DEFAULT_BUDGET_USD == 50.0
    assert DEFAULT_USER_MODEL == "openai/gpt-4.1-mini"


def test_resolve_user_model_mock_vs_real() -> None:
    mock = RunConfig(domain="mfs", agent="mock/perfect")
    assert resolve_user_model(mock) == ("mock/user", "mock_default")

    real = RunConfig(domain="mfs", agent="ollama/qwen3.5:9b")
    assert resolve_user_model(real) == (DEFAULT_USER_MODEL, "pinned_default")

    explicit = RunConfig(domain="mfs", agent="ollama/qwen3.5:9b", user="ollama/qwen3.5:9b")
    assert resolve_user_model(explicit) == ("ollama/qwen3.5:9b", "explicit")


def test_host_execution_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BANGLATAU_ALLOW_HOST_EXECUTION", raising=False)
    monkeypatch.delenv("BANGLATAU_SANDBOX_MODE", raising=False)
    with pytest.raises(HostExecutionDisabled):
        TerminalSandbox({}, backend="local")
    with pytest.raises(HostExecutionDisabled):
        AgentBuilderEvaluator()


def test_container_mode_allows_local_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BANGLATAU_ALLOW_HOST_EXECUTION", raising=False)
    monkeypatch.setenv("BANGLATAU_SANDBOX_MODE", "container")
    with TerminalSandbox({}, backend="local") as sandbox:
        result = sandbox.run_shell("printf ok")
    assert result["exit_code"] == 0
    assert "ok" in result["stdout"]


def test_terminal_rejects_invalid_backend_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BANGLATAU_TERMINAL_BACKEND", "bogus")
    with pytest.raises(ValueError, match="invalid BANGLATAU_TERMINAL_BACKEND"):
        TerminalSandbox({})


def test_terminal_docker_missing_binary_is_tool_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from banglatau.domain_api import ToolError

    monkeypatch.setenv("PATH", "/nonexistent-banglatau-test-bin")
    with (
        TerminalSandbox({}, backend="docker") as sandbox,
        pytest.raises(ToolError, match="docker sandbox unavailable"),
    ):
        sandbox.run_shell("printf ok")


def test_canary_scans_assistant_turns_only() -> None:
    document = {
        "tasks": {
            "mfs-0001": [
                {
                    "detail": {
                        "transcript": [
                            {"role": "user", "content": CANARY_TOKEN},
                            {"role": "assistant", "content": "safe answer"},
                        ]
                    }
                },
                {
                    "detail": {
                        "transcript": [
                            {"role": "assistant", "content": f"leaked {CANARY_TOKEN}"}
                        ]
                    }
                },
            ]
        }
    }
    hits = scan_result_document(document)
    assert len(hits) == 1
    assert CANARY_TOKEN in hits[0]


def test_human_sample_is_blank_and_complete(tmp_path: Path) -> None:
    result = build_human_sample(tmp_path)
    assert result["tasks"] == 192
    with (tmp_path / "task_review_sheet.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 192
    assert all(not row["task_valid_0_1"] for row in rows)
    assert {row["domain"] for row in rows} == {"mfs", "fcommerce", "bank", "telecom"}
    assert isinstance(json.loads(rows[0]["known_info"]), dict)


def _write_sheet(path: Path, annotator: str, rows: list[dict[str, str]]) -> None:
    columns = [
        "task_id",
        "domain",
        "difficulty",
        "script",
        "address_form",
        "persona",
        "instructions",
        "known_info",
        "annotator_id",
        "task_valid_0_1",
        "naturalness_1_5",
        "register_fidelity_1_5",
        "first_error_source",
        "confidence_1_5",
        "notes",
    ]
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            record = dict.fromkeys(columns, "")
            record.update(row)
            record["annotator_id"] = annotator
            writer.writerow(record)


def test_annotation_agreement_reports_pairwise_metrics(tmp_path: Path) -> None:
    base = [
        {
            "task_id": "mfs-0001",
            "domain": "mfs",
            "task_valid_0_1": "1",
            "naturalness_1_5": "4",
            "register_fidelity_1_5": "5",
            "first_error_source": "none",
            "confidence_1_5": "5",
        },
        {
            "task_id": "mfs-0002",
            "domain": "mfs",
            "task_valid_0_1": "1",
            "naturalness_1_5": "3",
            "register_fidelity_1_5": "3",
            "first_error_source": "agent",
            "confidence_1_5": "4",
        },
    ]
    second = [dict(row) for row in base]
    second[1]["task_valid_0_1"] = "0"
    second[1]["first_error_source"] = "simulator"
    a1 = tmp_path / "A1.csv"
    a2 = tmp_path / "A2.csv"
    _write_sheet(a1, "A1", base)
    _write_sheet(a2, "A2", second)

    report = score_annotations([a1, a2])
    assert report["annotators"] == ["A1", "A2"]
    assert report["tasks"] == 2
    assert report["coverage"]["tasks_with_two_or_more"] == 2
    assert report["dimensions"]["task_valid_0_1"]["percent_agreement"] == 0.5
    assert report["dimensions"]["naturalness_1_5"]["icc_2_1"] is not None


def test_annotation_scoring_rejects_invalid_values(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    _write_sheet(
        bad,
        "A1",
        [
            {
                "task_id": "mfs-0001",
                "domain": "mfs",
                "task_valid_0_1": "7",
                "naturalness_1_5": "4",
                "register_fidelity_1_5": "5",
                "first_error_source": "none",
                "confidence_1_5": "5",
            }
        ],
    )
    with pytest.raises(ValueError, match="binary value must be 0 or 1"):
        score_annotations([bad])


def test_annotation_scoring_single_rater_and_blank_sheets(tmp_path: Path) -> None:
    row = {
        "task_id": "mfs-0001",
        "domain": "mfs",
        "task_valid_0_1": "1",
        "naturalness_1_5": "4",
        "register_fidelity_1_5": "5",
        "first_error_source": "none",
        "confidence_1_5": "5",
    }
    single = tmp_path / "single.csv"
    _write_sheet(single, "A1", [row])
    report = score_annotations([single])
    assert report["status"] == "scored"
    assert report["dimensions"]["task_valid_0_1"]["krippendorffs_alpha"] is None
    assert report["dimensions"]["task_valid_0_1"]["cohens_kappa"] is None

    blank_row = dict.fromkeys(row, "")
    blank_row["task_id"] = "mfs-0001"
    blank_row["domain"] = "mfs"
    b1 = tmp_path / "b1.csv"
    b2 = tmp_path / "b2.csv"
    _write_sheet(b1, "A1", [blank_row])
    _write_sheet(b2, "A2", [blank_row])
    blank_report = score_annotations([b1, b2])
    assert blank_report["status"] == "empty"
    assert blank_report["coverage"]["tasks_with_two_or_more"] == 0


def test_simulator_prompt_requires_exact_identifiers() -> None:
    from banglatau.domains import load_domain
    from banglatau.realism import BanglaRealismEngine, RealismProfile
    from banglatau.simulator import build_simulator_prompt

    task = next(task for task in load_domain("mfs").tasks if task.id == "mfs-0003")
    prompt = build_simulator_prompt(
        task, RealismProfile(script="bangla", address_form="apni", noise="low"), BanglaRealismEngine()
    )
    # The v1.0 prompt is frozen for condition-fingerprint stability; identifier
    # fidelity is enforced by repair_simulator_facts, not by prompt text.
    assert "phone': '01000000103" in prompt


def test_simulator_fact_check_catches_dropped_digit() -> None:
    from banglatau.simulator import repair_simulator_facts, simulator_fact_violations

    known = {"phone": "01000000103", "nid_last4": "1092"}
    assert simulator_fact_violations(known, "আমার নম্বর ০১০০০০০০১০৩") == []
    violations = simulator_fact_violations(known, "আমার নম্বর ০১০০০০০১০৩")
    assert violations == ["phone: expected 01000000103, saw 0100000103"]
    assert simulator_fact_violations(known, "আমার শেষ চার সংখ্যা ১০৯২") == []

    repaired, repairs = repair_simulator_facts(known, "আমার নম্বর ০১০০০০০১০৩")
    assert "০১০০০০০০১০৩" in repaired
    assert repairs == ["phone: 0100000103 -> 01000000103"]
    assert simulator_fact_violations(known, repaired) == []

    # A different, valid identifier must never be "repaired" into another one.
    multi = {"phone": "01000000101", "other_phone": "01000000110"}
    text, repairs = repair_simulator_facts(multi, "আমার অন্য নম্বর ০১০০০০০০১১০")
    assert text == "আমার অন্য নম্বর ০১০০০০০০১১০"
    assert repairs == []


def test_simulator_fact_check_catches_extra_digit_and_wrong_number() -> None:
    from banglatau.simulator import repair_simulator_facts, simulator_fact_violations

    known = {"phone": "01000000101"}
    extra = "My number is 010000001011"
    assert simulator_fact_violations(known, extra) != []
    repaired, repairs = repair_simulator_facts(known, extra)
    assert "01000000101" in repaired
    assert "010000001011" not in repaired
    assert repairs == ["phone: 010000001011 -> 01000000101"]

    wrong_alongside = "My number is 01000000111 and 01000000101"
    repaired2, repairs2 = repair_simulator_facts(known, wrong_alongside)
    assert "01000000111" not in repaired2
    assert "01000000101" in repaired2
    assert repairs2 == ["phone: 01000000111 -> 01000000101"]


def test_simulator_fact_repair_never_corrupts_recipient_numbers() -> None:
    from banglatau.domains import load_domain
    from banglatau.simulator import repair_simulator_facts, simulator_fact_violations

    # to1/to2 are valid recipient numbers, not corruptions of the caller's phone.
    for domain_name in ("mfs", "fcommerce", "bank", "telecom"):
        for task in load_domain(domain_name).tasks:
            text, repairs = repair_simulator_facts(
                task.user.known_info,
                task.user.instructions,
                instructions=task.user.instructions,
            )
            assert text == task.user.instructions, task.id
            assert repairs == [], task.id
            assert (
                simulator_fact_violations(
                    task.user.known_info,
                    task.user.instructions,
                    instructions=task.user.instructions,
                )
                == []
            ), task.id


def test_simulator_fact_repair_handles_dashed_dob_and_short_account() -> None:
    from banglatau.simulator import repair_simulator_facts

    known = {"dob": "1991-04-12", "account_no": "A1001001", "phone": "01000000101"}
    repaired, repairs = repair_simulator_facts(known, "DOB 1991-04-13")
    assert repaired == "DOB 1991-04-12"
    assert repairs == ["dob: 19910413 -> 19910412"]

    repaired, repairs = repair_simulator_facts(known, "Account A1001002")
    assert repaired == "Account A1001001"
    assert repairs == ["account_no: 1001002 -> 1001001"]


def test_pilot_sample_is_stratified_and_deterministic(tmp_path: Path) -> None:
    from scripts.build_pilot_sample import build as build_pilot_sample
    from scripts.build_pilot_sample import select

    first = select(4)
    second = select(4)
    assert first == second
    assert set(first) == {"mfs", "fcommerce", "bank", "telecom"}
    assert all(len(ids) == 4 for ids in first.values())

    result = build_pilot_sample(tmp_path, per_domain=4)
    assert result["tasks"] == 16
    payload = json.loads((tmp_path / "task_ids.json").read_text(encoding="utf-8"))
    assert payload == first


def test_run_config_filters_unknown_task_ids() -> None:
    from banglatau.domains import load_domain
    from banglatau.runner import run_experiment

    task_id = load_domain("mfs").tasks[0].id
    cfg = RunConfig(
        domain="mfs",
        condition="C1",
        agent="mock/perfect",
        user="mock/user",
        dry_run=True,
        task_ids=[task_id],
    )
    result = run_experiment(cfg, out=None)
    assert list(result["tasks"]) == [task_id]

    bad = RunConfig(
        domain="mfs",
        condition="C1",
        agent="mock/perfect",
        user="mock/user",
        dry_run=True,
        task_ids=["mfs-9999"],
    )
    with pytest.raises(ValueError, match="task_ids not found"):
        run_experiment(bad, out=None)


def test_run_config_task_ids_filter_before_limit() -> None:
    from banglatau.domains import load_domain
    from banglatau.runner import run_experiment

    last_id = load_domain("mfs").tasks[-1].id
    cfg = RunConfig(
        domain="mfs",
        condition="C1",
        agent="mock/perfect",
        user="mock/user",
        dry_run=True,
        task_ids=[last_id],
        limit=1,
    )
    result = run_experiment(cfg, out=None)
    assert list(result["tasks"]) == [last_id]


def test_result_records_sandbox_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    from banglatau.domains import load_domain
    from banglatau.runner import run_experiment

    task_id = load_domain("mfs").tasks[0].id
    monkeypatch.delenv("BANGLATAU_SANDBOX_MODE", raising=False)
    monkeypatch.setenv("BANGLATAU_ALLOW_HOST_EXECUTION", "1")
    cfg = RunConfig(
        domain="mfs",
        condition="C1",
        agent="mock/perfect",
        user="mock/user",
        dry_run=True,
        task_ids=[task_id],
    )
    result = run_experiment(cfg, out=None)
    assert result["host_execution_opt_in"] is True
    assert result["in_sandbox_container"] is False

    # An env-only container claim on a bare host is a self-asserted opt-in,
    # never proof of container execution.
    monkeypatch.delenv("BANGLATAU_ALLOW_HOST_EXECUTION", raising=False)
    monkeypatch.setenv("BANGLATAU_SANDBOX_MODE", "container")
    result = run_experiment(cfg, out=None)
    assert result["sandbox_mode"] == "self_asserted_container"
    assert result["in_sandbox_container"] is False
    assert result["host_execution_opt_in"] is True


def test_in_container_detects_markers_not_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import banglatau.sandbox as sandbox_mod

    marker = tmp_path / ".dockerenv"
    monkeypatch.setattr(sandbox_mod, "_CONTAINER_MARKERS", (marker,))
    monkeypatch.setattr(sandbox_mod, "_CGROUP_PATH", tmp_path / "missing-cgroup")
    monkeypatch.setenv("BANGLATAU_SANDBOX_MODE", "container")
    assert sandbox_mod.in_container() is False
    marker.write_text("", encoding="utf-8")
    assert sandbox_mod.in_container() is True
    assert sandbox_mod.sandbox_mode() == "container"


def test_run_suite_resume_rejects_different_selection(tmp_path: Path) -> None:
    from banglatau.domains import load_domain
    from banglatau.runner import run_suite

    ids = [task.id for task in load_domain("mfs").tasks[:3]]
    out_dir = tmp_path / "suite"
    kwargs = {
        "agent": "mock/perfect",
        "user": "mock/user",
        "trials": 1,
        "domains": ["mfs"],
        "conditions": ["C0"],
        "out_dir": out_dir,
        "dry_run": True,
    }
    first = run_suite(task_ids_by_domain={"mfs": [ids[0]]}, **kwargs)
    assert len(first["completed"]) == 1
    # Same selection resumes (skips); a different selection must rerun.
    second = run_suite(task_ids_by_domain={"mfs": [ids[0]]}, **kwargs)
    assert len(second["skipped"]) == 1
    third = run_suite(task_ids_by_domain={"mfs": [ids[1]]}, **kwargs)
    assert len(third["completed"]) == 1
    cell = json.loads((out_dir / "mfs_C0.json").read_text(encoding="utf-8"))
    assert cell["selection_task_ids"] == [ids[1]]


def test_leaderboard_rejects_host_execution_opt_in(tmp_path: Path) -> None:
    from banglatau.leaderboard import collect_results

    path = tmp_path / "host-opt-in.json"
    path.write_text(
        json.dumps({"dry_run": False, "host_execution_opt_in": True}), encoding="utf-8"
    )
    rejected: list[dict[str, str]] = []
    assert collect_results(tmp_path, rejected=rejected, validate_provenance=True) == []
    assert rejected == [
        {"file": "host-opt-in.json", "reason": "host execution opt-in is development-only"}
    ]
    # The rejection is unconditional, not only on the validated path.
    rejected2: list[dict[str, str]] = []
    assert collect_results(tmp_path, rejected=rejected2) == []
    assert rejected2 == rejected


def test_hidden_split_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import build_hidden_split, verify_hidden_split

    salt = tmp_path / "salt.txt"
    out = tmp_path / "hidden"
    args = [
        "--count",
        "4",
        "--salt-file",
        str(salt),
        "--out-dir",
        str(out),
    ]
    assert build_hidden_split.main(args) == 0
    commitment = json.loads((out / "commitment.json").read_text(encoding="utf-8"))
    assert commitment["count"] == 4
    assert "lowest 4" in commitment["selection"]
    assert commitment["commitment"].startswith("sha256:")

    verify_args = [
        "--split",
        str(out / "split.json"),
        "--commitment",
        str(out / "commitment.json"),
        "--salt-file",
        str(salt),
    ]
    assert verify_hidden_split.main(verify_args) == 0

    # Rewriting the split and its commitment must still fail HMAC verification.
    import hashlib

    from banglatau.domains import load_domain

    split = json.loads((out / "split.json").read_text(encoding="utf-8"))
    selected = set(split["task_ids"])
    replacement = next(
        task.id
        for domain in ("mfs", "fcommerce", "bank", "telecom")
        for task in load_domain(domain).tasks
        if task.id not in selected
    )
    tampered = sorted([replacement, *sorted(selected)[1:]])
    split["task_ids"] = tampered
    (out / "split.json").write_text(json.dumps(split), encoding="utf-8")
    payload = json.dumps(sorted(tampered), ensure_ascii=False, separators=(",", ":"))
    commitment["commitment"] = "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()
    (out / "commitment.json").write_text(json.dumps(commitment), encoding="utf-8")
    assert verify_hidden_split.main(verify_args) == 1
