"""Tests for BanglaTau v15.0 (BanglaTau-Apex: 1,571 tasks, Merkle proofs, BanglaTau-Agent-9B)."""

from __future__ import annotations

import json
from pathlib import Path

from banglatau.core.merkle import (
    build_merkle_bundle,
    export_compliance_bundle,
    redact_pii,
    verify_merkle_proof,
)
from banglatau.domains import load_domain
from banglatau.oracle import replay
from banglatau.schema import load_tasks
from banglatau.tasksets import load_manifest, verify_taskset


def test_v15_version_and_1500_plus_milestone() -> None:
    # Package version is standardized to 1.0.0 and no longer tracks suite
    # editions (v10..v15); the manifest milestone below is the real guard.
    versions = (
        "v10.0-1000",
        "v11.0-os",
        "v12.0-b2b",
        "v13.0-continual",
        "v14.0-meta",
        "v15.0-apex",
    )
    total = sum(int(load_manifest(v)["total_tasks"]) for v in versions)
    assert total == 1571
    assert total >= 1500


def test_merkle_trajectory_proofs_and_pii_redaction() -> None:
    raw = {"phone": "01000000101", "pin": "1234", "nid": "NID-1234567890", "amount": 500}
    masked = redact_pii(raw)
    assert "01000000101" not in json.dumps(masked)
    assert masked["pin"] == "***REDACTED***"
    assert "NID-1234567890" not in masked["nid"]

    steps = [
        {"turn_index": 0, "tool_name": "get_balance", "args": {"phone": "01000000101"}, "db_state_hash": "sha256:aa"},
        {"turn_index": 1, "tool_name": "send_money", "args": {"phone": "01000000102", "pin": "9999"}, "db_state_hash": "sha256:bb"},
        {"turn_index": 2, "tool_name": "create_dispute", "args": {"txn_id": "T9981"}, "db_state_hash": "sha256:cc"},
    ]
    bundle = build_merkle_bundle("run-apex-1", steps)
    assert bundle.merkle_root.startswith("sha256:")
    assert len(bundle.steps) == 3

    for step in bundle.steps:
        assert verify_merkle_proof(step.leaf_hash, step.proof, bundle.merkle_root)
    assert not verify_merkle_proof("sha256:" + "f" * 64, bundle.steps[0].proof, bundle.merkle_root)

    exported = export_compliance_bundle("run-apex-1", steps)
    assert exported["schema"] == "banglatau-merkle-v15"
    assert exported["step_count"] == 3
    assert "01000000101" not in json.dumps(exported)


def test_colab_notebook_and_ollama_modelfile() -> None:
    nb_path = Path("notebooks/train_banglatau_agent_9b.ipynb")
    assert nb_path.is_file()
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) >= 3

    mf_path = Path("modelfiles/BanglaTau-Agent-9B.Modelfile")
    assert mf_path.is_file()
    mf_text = mf_path.read_text(encoding="utf-8")
    assert "FROM " in mf_text
    assert "SYSTEM " in mf_text


def test_v15_apex_manifest_and_oracle_replay() -> None:
    res = verify_taskset("v15.0-apex")
    assert res["ok"], res
    assert res["total_tasks"] == 100

    apex_root = Path("eval/v15.0-apex/domains")
    for d in ("mfs", "fcommerce", "bank", "telecom", "civic_gov"):
        dom = load_domain(d)
        tasks = load_tasks(d, root=apex_root)
        for t in tasks[:2]:
            r = replay(t, dom)
            assert r.ok, r
