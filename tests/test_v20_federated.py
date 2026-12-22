"""Tests for BanglaTau v20.0 (BanglaTau-2000: 2,071 tasks, C23, Federated Registry, BanglaTau-Agent-v2)."""

from __future__ import annotations

import json
from pathlib import Path

from banglatau.conditions import ALL_CONDITIONS, get_condition
from banglatau.domains import load_domain
from banglatau.federation import (
    FederatedNodeEntry,
    build_federation_manifest,
    sign_federated_node,
    verify_federation_file,
    verify_federation_manifest,
)
from banglatau.oracle import replay
from banglatau.schema import load_tasks
from banglatau.tasksets import load_manifest, verify_taskset
from banglatau.verify.invariants import verify_trajectory_invariants


def test_v20_version_conditions_and_2000_plus_milestone() -> None:
    # Package version is standardized to 1.0.0 and no longer tracks suite
    # editions (v10..v20); the condition and manifest milestones below are
    # the real guards.
    c23 = get_condition("C23")
    assert c23.key == "autonomous-federated"
    assert get_condition("federated").id == "C23"
    assert len(ALL_CONDITIONS) >= 24  # C0..C23+

    canonical_versions = (
        "v10.0-1000",
        "v11.0-os",
        "v12.0-b2b",
        "v13.0-continual",
        "v14.0-meta",
        "v15.0-apex",
        "v16.0-a2a",
        "v17.0-causal",
        "v18.0-southasia",
        "v19.0-field",
        "v20.0-2000",
    )
    total = sum(int(load_manifest(v)["total_tasks"]) for v in canonical_versions)
    assert total == 2071
    assert total >= 2020


def test_federation_registry_signing_and_tamper_detection() -> None:
    fed_res = verify_federation_file("eval/federation_manifest.json")
    assert fed_res["ok"] is True
    assert fed_res["canonical_public_tasks"] >= 2071

    wf_path = Path(".github/workflows/verify-federated.yml")
    assert wf_path.is_file()
    assert "verify_federation_file" in wf_path.read_text(encoding="utf-8")

    node = sign_federated_node(
        FederatedNodeEntry(
            node_id="partner-lab-node",
            organization="Synthetic University Lab",
            public_split_version="v20.0-2000",
            private_holdout_tasks=50,
            merkle_root="sha256:" + "a" * 64,
            rotating_window="2026-Q4",
        ),
        signing_key="custom-key",
    )
    manifest = build_federation_manifest(
        banglatau_version="20.0.0",
        canonical_public_tasks=2071,
        nodes=[node],
    )
    ok_verdict = verify_federation_manifest(manifest, signing_key="custom-key", verify_public_splits=False)
    assert ok_verdict.ok is True

    # Tampered holdout count breaks both node HMAC and registry digest
    tampered = json.loads(json.dumps(manifest))
    tampered["nodes"][0]["private_holdout_tasks"] = 999
    bad_verdict = verify_federation_manifest(tampered, signing_key="custom-key", verify_public_splits=False)
    assert bad_verdict.ok is False
    assert len(bad_verdict.errors) >= 1


def test_banglatau_agent_v2_notebook_and_modelfiles() -> None:
    nb_path = Path("notebooks/train_banglatau_agent_v2.ipynb")
    assert nb_path.is_file()
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert "verify_trajectory_invariants" in json.dumps(nb["cells"])

    for mf in (
        Path("modelfiles/BanglaTau-Agent-v2-4B.Modelfile"),
        Path("modelfiles/BanglaTau-Agent-v2-9B.Modelfile"),
    ):
        assert mf.is_file()
        txt = mf.read_text(encoding="utf-8")
        assert "FROM " in txt and "SYSTEM " in txt


def test_v20_capstone_manifest_oracle_and_invariants() -> None:
    res = verify_taskset("v20.0-2000")
    assert res["ok"], res
    assert res["total_tasks"] == 100

    v20_root = Path("eval/v20.0-2000/domains")
    for d in ("mfs", "fcommerce", "bank", "telecom", "civic_gov"):
        dom = load_domain(d)
        tasks = load_tasks(d, root=v20_root)
        for t in tasks[:2]:
            r = replay(t, dom)
            assert r.ok, r
            verdict = verify_trajectory_invariants(
                d,
                [{"tool": a.tool, "args": a.args} for a in t.expected_actions],
                outcome_pass=True,
            )
            assert verdict.trajectory_pass is True
