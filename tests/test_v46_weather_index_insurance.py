"""v46-50 weather-index insurance claims (Agri-FinTech extension)."""

from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle


def test_weather_index_insurance_domain() -> None:
    dom = load_domain("weather_index_insurance")
    assert len(dom.tasks) >= 60
    for name in ["get_farmer","get_policy","list_policies","file_weather_claim"]:
        assert name in dom.tools


def test_weather_index_insurance_oracle() -> None:
    res = run_oracle("weather_index_insurance")
    assert all(r.ok for r in res)


def test_claim_rules() -> None:
    dom = load_domain("weather_index_insurance")
    db = dom.fresh_db()
    claim = dom.tools["file_weather_claim"]
    M = claim.args_model
    out = claim.fn(db, M.model_validate({"farmer_id":"WF-1001","nid_last4":"2001","dob":"1981-02-15","policy_id":"WIP-5001","event_type":"flood","observed_index":90}))
    assert out["status"] == "approved"
    with pytest.raises(ToolError):
        claim.fn(db, M.model_validate({"farmer_id":"WF-1001","nid_last4":"2001","dob":"1981-02-15","policy_id":"WIP-5001","event_type":"flood","observed_index":90}))
