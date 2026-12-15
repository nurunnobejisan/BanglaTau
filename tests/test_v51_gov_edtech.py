"""v51-55 gov_services and edtech domains."""

from __future__ import annotations

from banglatau.domains import load_domain
from banglatau.oracle import run_oracle


def test_gov_services() -> None:
    dom = load_domain("gov_services")
    assert len(dom.tasks) >= 60
    res = run_oracle("gov_services")
    assert all(r.ok for r in res)


def test_edtech() -> None:
    dom = load_domain("edtech")
    assert len(dom.tasks) >= 60
    res = run_oracle("edtech")
    assert all(r.ok for r in res)
