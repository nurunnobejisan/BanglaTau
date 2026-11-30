"""Tests for the dataset inventory command."""

from __future__ import annotations

import json

import pytest
from banglatau.cli import main
from banglatau.tasksets import load_manifest


def _run(argv: list[str]) -> dict:
    from banglatau.cli import build_parser

    parser = build_parser()
    args = parser.parse_args(argv)
    captured: dict = {}
    original = print

    def fake_print(*values: object, **kwargs: object) -> None:
        if values:
            captured["text"] = str(values[0])

    import builtins

    builtins.print = fake_print
    try:
        assert args.func(args) == 0
    finally:
        builtins.print = original
    return json.loads(captured["text"])


def test_inventory_covers_all_domains() -> None:
    payload = _run(["inventory"])
    assert set(payload) == {"mfs", "fcommerce", "bank", "telecom"}
    assert (
        sum(domain["tasks"] for domain in payload.values()) == load_manifest("v1.0")["total_tasks"]
    )


def test_inventory_domain_shape() -> None:
    domain = _run(["inventory", "--domain", "mfs"])["mfs"]
    assert domain["tasks"] > 0
    assert domain["read_tools"] > 0
    assert domain["write_tools"] > 0
    assert domain["db_records"]
    assert domain["policy_chars"]["en"] > 0
    assert domain["policy_chars"]["bn"] > 0
    assert sum(domain["by_script"].values()) == domain["tasks"]
    assert sum(domain["by_difficulty"].values()) == domain["tasks"]


def test_inventory_rejects_unknown_domain() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["inventory", "--domain", "missing"])
    assert excinfo.value.code == 2
