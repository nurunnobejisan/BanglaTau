"""Phase 7 tests: local eval commands and provenance sidecar (no GPU needed)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
if str(SCRIPTS_TRAIN) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_TRAIN))

import record_provenance as rp  # noqa: E402


def test_dry_run_emits_full_evaluation_order() -> None:
    env = dict(os.environ, DRY_RUN="1")
    proc = subprocess.run(
        ["bash", str(SCRIPTS_TRAIN / "eval_local.sh")],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    out = proc.stdout
    stages = [
        "baseline",
        "sft",
        "sft_dpo",
        "sft_dpo_grpo",
        "no_cmi_curriculum",
        "paired_c0_c3",
        "no_address_reward",
    ]
    positions = [out.index(f"--served-model-name {name} ") for name in stages]
    assert positions == sorted(positions)
    assert "--enable-auto-tool-choice --tool-call-parser qwen" in out
    assert "--trials 4 --max-steps 30 --conditions C0,C1,C2,C3" in out
    assert "BANGLATAU_DOMAINS=" + str(ROOT / "train" / "domains") in out
    assert "agent_temperature=0.0 user_temperature=0.7" in out
    assert "--check-only" in out
    assert "train/PROVENANCE.json" in out
    assert "localhost:8000" not in out  # endpoint is never hard-coded


def _result(run_id: str, compliance: float) -> dict[str, object]:
    return {
        "run_id": run_id,
        "domain": "mfs",
        "condition_id": "C2",
        "aggregate": {"pass_hat": {}, "mean_reward": 0.0},
        "tasks": {},
        "simulator_compliance": compliance,
        "simulator_noncompliant": compliance < 0.90,
    }


def test_provenance_sidecar_does_not_touch_result_json(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    result_path = run_dir / "mfs_C2.json"
    original = json.dumps(_result("run-abc", 0.95), sort_keys=True) + "\n"
    result_path.write_text(original, encoding="utf-8")
    sidecar_path = tmp_path / "PROVENANCE.json"
    sidecar = rp.record(
        [run_dir],
        out=sidecar_path,
        stage="sft",
        trained_on="BanglaTau-Train-hash",
        decontaminated=True,
        dry_run=False,
    )
    assert sidecar["runs"]["run-abc"]["stage"] == "sft"
    assert sidecar["runs"]["run-abc"]["compliance_ok"] is True
    assert result_path.read_text(encoding="utf-8") == original  # schema/bytes untouched
    assert json.loads(result_path.read_text(encoding="utf-8")).keys() == _result("x", 1.0).keys()


def test_compliance_gate_rejects_low_simulator_compliance(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "mfs_C2.json").write_text(
        json.dumps(_result("run-bad", 0.85), sort_keys=True) + "\n", encoding="utf-8"
    )
    ok, problems = rp.check_compliance([run_dir])
    assert not ok and problems
    assert (
        rp.main(["--run-dir", str(run_dir), "--check-only", "--out", str(tmp_path / "p.json")]) == 1
    )


def test_missing_results_are_marked_not_measured(tmp_path: Path) -> None:
    sidecar = rp.record(
        [tmp_path / "missing"],
        out=tmp_path / "PROVENANCE.json",
        stage="baseline",
        trained_on="none",
        decontaminated=False,
        dry_run=True,
    )
    assert "not_measured" in sidecar and sidecar["runs"] == {}
