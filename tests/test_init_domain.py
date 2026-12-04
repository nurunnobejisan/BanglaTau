"""Tests for `banglatau init-domain`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from banglatau.scaffold import canonical_json, init_domain, nfc, nfc_hash

SAMPLE_OPENAPI = {
    "openapi": "3.0.3",
    "info": {"title": "My Bank API", "version": "1.2.3"},
    "paths": {
        "/accounts": {
            "get": {"operationId": "listAccounts", "summary": "List accounts"},
            "post": {"operationId": "createAccount", "summary": "Create account", "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Account"}}}}},
        },
        "/accounts/{id}": {
            "get": {"operationId": "getAccount", "summary": "Get account", "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}]}
        },
    },
    "components": {
        "schemas": {
            "Account": {
                "type": "object",
                "required": ["account_no"],
                "properties": {"account_no": {"type": "string"}, "name": {"type": "string"}, "balance": {"type": "number"}},
            }
        }
    },
}


def test_init_domain_generates_full_scaffold(tmp_path: Path) -> None:
    spec = tmp_path / "openapi.json"
    spec.write_text(json.dumps(SAMPLE_OPENAPI), encoding="utf-8")
    target = init_domain("mybank", spec, tmp_path / "out" / "mybank", root=tmp_path)
    assert target.exists()
    for rel in ["schema.py", "tools.py", "db.py", "mock_db.json", "hashing.py", "tasks.jsonl", "policies/policy.en.md", "policies/policy.bn.md"]:
        assert (target / rel).exists(), rel
    assert list((target / "tests").glob("test_*.py"))
    assert (target / "policies" / "policy.en.md").exists()
    # canonical NFC hashing helpers generated
    assert nfc("ক্রেন") == "ক্রেন"
    assert canonical_json({"b": 1, "a": "x"}) == '{"a":"x","b":1}'
    assert nfc_hash({}).startswith("sha256:")


def test_generated_tasks_jsonl_is_valid_task(tmp_path: Path) -> None:
    spec = tmp_path / "openapi.json"
    spec.write_text(json.dumps(SAMPLE_OPENAPI), encoding="utf-8")
    target = init_domain("mybank", spec, tmp_path / "mybank", root=tmp_path)
    from banglatau.schema import Task

    lines = [json.loads(line) for line in (target / "tasks.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines
    task = Task.model_validate(lines[0])
    assert task.id == "mybank-0001"
    assert task.domain == "mybank"
    assert task.final_db_hash.startswith("sha256:")


def test_init_domain_rejects_bad_name_and_missing_spec(tmp_path: Path) -> None:
    spec = tmp_path / "openapi.json"
    spec.write_text(json.dumps(SAMPLE_OPENAPI), encoding="utf-8")
    with pytest.raises(ValueError):
        init_domain("Bad Name", spec, tmp_path / "x", root=tmp_path)
    with pytest.raises(FileNotFoundError):
        init_domain("ok", tmp_path / "nope.json", tmp_path / "y", root=tmp_path)
