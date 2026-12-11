"""Shared pytest fixtures for BanglaTau."""

from __future__ import annotations

from pathlib import Path

import pytest
from banglatau.domains import load_domain

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _trusted_test_sandbox(monkeypatch: pytest.MonkeyPatch):
    """Tests exercise trusted fixture commands, not model-generated code.

    Production defaults stay fail-closed; this fixture only makes the test
    process explicit about using the local sandbox.
    """
    monkeypatch.setenv("BANGLATAU_ALLOW_HOST_EXECUTION", "1")
    monkeypatch.setenv("BANGLATAU_TERMINAL_BACKEND", "local")


@pytest.fixture(scope="session")
def domains_root():
    return ROOT / "domains"


@pytest.fixture
def domain_factory():
    def _make(name):
        return load_domain(name)

    return _make


@pytest.fixture
def mfs():
    return load_domain("mfs")


@pytest.fixture
def fcommerce():
    return load_domain("fcommerce")


@pytest.fixture
def bank():
    return load_domain("bank")


@pytest.fixture
def telecom():
    return load_domain("telecom")


@pytest.fixture
def fresh_mfs(mfs):
    return mfs.fresh_db()


@pytest.fixture
def fresh_fcommerce(fcommerce):
    return fcommerce.fresh_db()


@pytest.fixture
def fresh_bank(bank):
    return bank.fresh_db()


@pytest.fixture
def fresh_telecom(telecom):
    return telecom.fresh_db()
