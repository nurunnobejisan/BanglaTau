from __future__ import annotations

from banglatau.domains import list_domains, load_domain
from banglatau.tasksets import load_manifest


def test_list_domains():
    names = list_domains()
    assert set(names) == {"mfs", "fcommerce", "bank", "telecom"}


def test_load_domain_tools():
    d = load_domain("mfs")
    assert d.name == "mfs"
    assert "send_money" in d.tools
    assert len(d.read_tools) + len(d.write_tools) == len(d.tools)


def test_fresh_db_deepcopy(mfs):
    db1 = mfs.fresh_db()
    db2 = mfs.fresh_db()
    db1["accounts"][0]["balance"] = 0
    assert db2["accounts"][0]["balance"] != 0


def test_policy_files_loaded(mfs):
    assert "Shapla Pay" in mfs.policy_en or "Shapla Pay" in mfs.policy_bn
    assert len(mfs.policy_en) > 100


def test_tasks_loaded(mfs):
    assert len(mfs.tasks) == load_manifest("v1.0")["per_domain_counts"]["mfs"]
    assert all(t.domain == "mfs" for t in mfs.tasks)


def test_domain_cache():
    a = load_domain("bank")
    b = load_domain("bank")
    assert a is b


def test_load_domain_missing():
    import pytest

    with pytest.raises(KeyError):
        load_domain("nope-domain-xyz")
