"""Unit, SQLite, invariant, and 800/800 oracle tests for BanglaTau v21.0 (`KrishiLoan`, `C24`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from banglatau import __version__
from banglatau.conditions import ALL_CONDITIONS, get_condition
from banglatau.domain_api import ToolError
from banglatau.domains import load_domain
from banglatau.hashing import canonical_json, db_hash
from banglatau.oracle import run_oracle
from banglatau.schema import load_tasks
from banglatau.tasksets import verify_taskset
from domains.agrifin.db import materialize_sqlite, sqlite_state_hash

ROOT = Path(__file__).resolve().parent.parent


def test_v21_version_and_c24_condition() -> None:
    assert __version__ == "1.0.0"
    c24 = get_condition("C24")
    assert c24.key == "agrifin-seasonal-credit"
    assert c24.surface_mode == "agrifin_seasonal_credit"
    assert "Agri-Credit" in c24.label_en
    assert "কৃষি ঋণ" in c24.label_bn
    assert len(ALL_CONDITIONS) == 25  # C0..C24


def test_agrifin_domain_tools_circulars_and_sqlite_hash() -> None:
    dom = load_domain("agrifin")
    assert len(dom.tools) == 10
    assert len(dom.kb_docs) == 30
    assert len(dom.tasks) == 48

    conn1 = materialize_sqlite(dom.fresh_db())
    conn2 = materialize_sqlite(dom.fresh_db())
    h1 = sqlite_state_hash(conn1)
    h2 = sqlite_state_hash(conn2)
    assert h1 == h2
    assert h1.startswith("sha256:")
    conn1.close()
    conn2.close()


def test_agrifin_identity_invariant_and_moratorium_rules() -> None:
    dom = load_domain("agrifin")
    db = dom.fresh_db()
    farmer = db["farmers"][0]
    loan = db["crop_loans"][0]

    # Pre-condition invariant: mutating before verify_farmer_identity MUST fail
    rep_tool = dom.tools["record_harvest_repayment"]
    with pytest.raises(ToolError, match="identity verification required"):
        rep_tool.fn(
            db,
            rep_tool.args_model.model_validate(
                {
                    "farmer_id": farmer["farmer_id"],
                    "loan_id": loan["loan_id"],
                    "amount_bdt": 2000,
                    "on_time_harvest": True,
                }
            ),
        )

    # Verify identity, then apply moratorium in flood zone -> succeeds
    ver_tool = dom.tools["verify_farmer_identity"]
    ver_res = ver_tool.fn(
        db,
        ver_tool.args_model.model_validate(
            {
                "farmer_id": farmer["farmer_id"],
                "phone": farmer["phone"],
                "nid_or_krishi_card": farmer["nid"],
            }
        ),
    )
    assert ver_res["verified"] is True

    mor_tool = dom.tools["apply_seasonal_moratorium"]
    mor_res = mor_tool.fn(
        db,
        mor_tool.args_model.model_validate(
            {
                "farmer_id": farmer["farmer_id"],
                "loan_id": loan["loan_id"],
                "circular_id": "CIR-AGRI-2026-01",
            }
        ),
    )
    assert mor_res["status"] == "approved"

    # Non-flood zone farmer (Bogura, idx 4) MUST be rejected for flood moratorium
    non_flood_farmer = db["farmers"][4]
    non_flood_loan = db["crop_loans"][4]
    ver_tool.fn(
        db,
        ver_tool.args_model.model_validate(
            {
                "farmer_id": non_flood_farmer["farmer_id"],
                "phone": non_flood_farmer["phone"],
                "nid_or_krishi_card": non_flood_farmer["krishi_card_id"],
            }
        ),
    )
    with pytest.raises(ToolError, match="not eligible for flood moratorium"):
        mor_tool.fn(
            db,
            mor_tool.args_model.model_validate(
                {
                    "farmer_id": non_flood_farmer["farmer_id"],
                    "loan_id": non_flood_loan["loan_id"],
                    "circular_id": "CIR-AGRI-2026-01",
                }
            ),
        )


def test_v21_agrifin_800_tasks_manifest_uniqueness_and_full_oracle() -> None:
    res = verify_taskset("v21.0-agrifin")
    assert res["ok"] is True, res
    assert res["total_tasks"] == 800

    # Root 48 tasks oracle
    root_oracle = run_oracle("agrifin")
    assert len(root_oracle) == 48
    assert all(r.ok for r in root_oracle)

    # Full 800/800 eval tasks deterministic oracle replay & uniqueness check
    dom = load_domain("agrifin")
    tasks = load_tasks("agrifin", root=ROOT / "eval" / "v21.0-agrifin" / "domains")
    assert len(tasks) == 800
    assert len({t.user.instructions for t in tasks}) == 800
    assert len({canonical_json([a.model_dump() for a in t.expected_actions]) for t in tasks}) == 800

    for t in tasks:
        fresh = dom.fresh_db()
        for act in t.expected_actions:
            spec = dom.tools[act.tool]
            spec.fn(fresh, spec.args_model.model_validate(act.args))
        assert db_hash(fresh) == t.final_db_hash, f"hash mismatch on {t.id}"
