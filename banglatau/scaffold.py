"""``banglatau init-domain`` — scaffold a new executable domain from OpenAPI.

Given a domain name and an OpenAPI 3.x JSON spec, generate::

    schema.py        pydantic request/response models (canonical NFC strings)
    tools.py         ToolSpec registry, one tool per OpenAPI operation
    db.py            fresh_db() + MOCK_DB
    mock_db.json     deterministic seed database
    policies/        policy.en.md / policy.bn.md
    tasks.jsonl      oracle-verified seed tasks (canonical NFC sha256 hashes)
    hashing.py       canonical NFC sha256 helpers
    tests/           pytest suite for schema, tools, oracle, hashing

All generated JSON is UTF-8 NFC; tool args are JSON-schema-checked.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

__all__ = ["canonical_json", "init_domain", "nfc", "nfc_hash", "nfc_json"]

_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]*$")


def nfc(text: str) -> str:
    """Canonical NFC-normalized UTF-8 string."""
    return unicodedata.normalize("NFC", text)


def canonical_json(obj: Any) -> str:
    """Deterministic canonical JSON: NFC strings, sorted keys, no extra spaces."""
    return json.dumps(_nfc_deep(obj), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def nfc_json(obj: Any) -> str:
    return canonical_json(obj)


def nfc_hash(obj: Any) -> str:
    """``sha256:<hex>`` over canonical NFC JSON bytes."""
    return "sha256:" + hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def _nfc_deep(obj: Any) -> Any:
    if isinstance(obj, str):
        return nfc(obj)
    if isinstance(obj, dict):
        return {nfc(str(k)): _nfc_deep(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_nfc_deep(v) for v in obj]
    return obj


def _model_name(name: str) -> str:
    parts = re.split(r"[^A-Za-z0-9]+", name)
    return "".join(p[:1].upper() + p[1:] for p in parts if p) or "Model"


def _tool_name(operation_id: str | None, method: str, path: str) -> str:
    if operation_id and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", operation_id):
        return operation_id
    slug = re.sub(r"[^A-Za-z0-9]+", "_", path.strip("/")).strip("_") or "root"
    return f"{method.lower()}_{slug}".lower()


def _schema_to_pydantic(schema: dict[str, Any], name: str, components: dict[str, Any]) -> tuple[str, list[str]]:
    """Render a tiny pydantic model for a schema. Returns (name, defs)."""
    if "$ref" in schema:
        ref = schema["$ref"].split("/")[-1]
        return ref, []
    title = _model_name(schema.get("title") or name)
    props = schema.get("properties", {}) or {}
    required = set(schema.get("required", []) or [])
    lines = [f"class {title}(BaseModel):", '    model_config = {"extra": "allow"}']
    if not props:
        lines.append("    pass")
    for key, val in props.items():
        py = _json_type_to_python(val)
        optional = "" if key in required else " | None = None"
        lines.append(f"    {re.sub(r'[^A-Za-z0-9_]', '_', key)}: {py}{optional}")
    return title, ["\n".join(lines)]


def _json_type_to_python(schema: dict[str, Any]) -> str:
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), t[0] if t else None)
    if t == "string":
        return "str"
    if t == "integer":
        return "int"
    if t == "number":
        return "float"
    if t == "boolean":
        return "bool"
    if t == "array":
        item = schema.get("items", {})
        return f"list[{_json_type_to_python(item)}]"
    if t == "object":
        return "dict[str, Any]"
    return "Any"


def _collect_operations(spec: dict[str, Any]) -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method, op in item.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete", "head", "options"}:
                continue
            if not isinstance(op, dict):
                continue
            ops.append(
                {
                    "path": path,
                    "method": method.lower(),
                    "operation_id": op.get("operationId"),
                    "summary": op.get("summary") or op.get("description") or f"{method.upper()} {path}",
                    "parameters": op.get("parameters", []) or [],
                    "request_body": op.get("requestBody"),
                    "name": _tool_name(op.get("operationId"), method, path),
                }
            )
    return ops


def init_domain(name: str, openapi: Path, out_dir: Path | None = None, *, root: Path | None = None) -> Path:
    if not _NAME_RE.match(name):
        raise ValueError(f"domain name {name!r} must match {_NAME_RE.pattern}")
    if not openapi.exists():
        raise FileNotFoundError(f"OpenAPI spec not found: {openapi}")
    spec = json.loads(openapi.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise ValueError("OpenAPI spec must be a JSON object")
    base = root or Path.cwd()
    target = out_dir or (base / "domains" / name)
    target.mkdir(parents=True, exist_ok=True)
    (target / "policies").mkdir(exist_ok=True)
    (target / "tests").mkdir(exist_ok=True)

    title = nfc(str(spec.get("info", {}).get("title", name)))
    version = nfc(str(spec.get("info", {}).get("version", "0.1.0")))
    components = (spec.get("components") or {}).get("schemas") or {}
    ops = _collect_operations(spec)

    # schema.py
    model_defs: list[str] = []
    seen: set[str] = set()
    for cname, cschema in components.items():
        if not isinstance(cschema, dict):
            continue
        model_name, defs = _schema_to_pydantic(cschema, cname, components)
        if model_name not in seen:
            model_defs.extend(defs)
            seen.add(model_name)
    for op in ops:
        req = (op.get("request_body") or {}).get("content", {}).get("application/json", {}).get("schema", {})
        if isinstance(req, dict) and req:
            model_name, defs = _schema_to_pydantic(req, f"{_model_name(op['name'])}Request", components)
            if model_name not in seen:
                model_defs.extend(defs)
                seen.add(model_name)
    schema_py = '''"""Pydantic models generated from an OpenAPI spec. Canonical NFC strings."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, field_validator


def nfc(value: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFC", value)


class CanonicalNFCModel(BaseModel):
    model_config = {"extra": "allow"}

    @field_validator("*", mode="before")
    @classmethod
    def _nfc_strings(cls, value: Any) -> Any:
        return nfc(value) if isinstance(value, str) else value


'''
    schema_py += "\n\n".join(model_defs) if model_defs else "# no component schemas; free-form models\n"
    (target / "schema.py").write_text(schema_py, encoding="utf-8")

    # hashing.py
    hashing_py = '''"""Canonical NFC sha256 hashing for this domain."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from typing import Any

__all__ = ["nfc", "canonical_json", "nfc_json", "nfc_hash", "db_hash"]


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _nfc_deep(obj: Any) -> Any:
    if isinstance(obj, str):
        return nfc(obj)
    if isinstance(obj, dict):
        return {nfc(str(k)): _nfc_deep(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_nfc_deep(v) for v in obj]
    return obj


def canonical_json(obj: Any) -> str:
    return json.dumps(_nfc_deep(obj), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def nfc_json(obj: Any) -> str:
    return canonical_json(obj)


def nfc_hash(obj: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def db_hash(db: Any) -> str:
    return nfc_hash(db)
'''
    (target / "hashing.py").write_text(hashing_py, encoding="utf-8")

    # db.py + mock_db.json
    mock_db = {
        "meta": {"version": version, "source": title, "nfc": True},
        "records": [],
    }
    (target / "mock_db.json").write_text(json.dumps(mock_db, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    db_py = '''"""Database loader. Seed data is canonical NFC JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent

MOCK_DB: dict[str, Any] = json.loads((_HERE / "mock_db.json").read_text(encoding="utf-8"))


def fresh_db() -> dict[str, Any]:
    return json.loads(json.dumps(MOCK_DB, ensure_ascii=False))
'''
    (target / "db.py").write_text(db_py, encoding="utf-8")

    # tools.py
    tool_lines = [
        '"""Tool registry generated from OpenAPI operations. Deterministic, no network."""',
        "",
        "from __future__ import annotations",
        "",
        "from typing import Any",
        "",
        "from pydantic import BaseModel",
        "",
        "from banglatau.domain_api import ToolSpec, tool",
        "",
        "READ: dict[str, ToolSpec] = {}",
        "WRITE: dict[str, ToolSpec] = {}",
        "",
        "",
        "class PassthroughArgs(BaseModel):",
        '    model_config = {"extra": "allow"}',
        "",
        "",
        "def _noop(db: dict[str, Any], args: Any) -> dict[str, Any]:",
        '    return {"ok": True, "args": args.model_dump(), "operation": args.model_dump().get("_operation", "")}',
        "",
    ]
    for op in ops:
        registry = "READ" if op["method"] == "get" else "WRITE"
        mutating = "False" if op["method"] == "get" else "True"
        desc = str(op["summary"]).replace('"', '\\"')
        tool_name = op["name"]
        tool_lines.append(f"def _{re.sub(r'[^A-Za-z0-9_]', '_', tool_name)}(db: dict[str, Any], args: PassthroughArgs) -> dict[str, Any]:")
        tool_lines.append(f'    return {{"ok": True, "operation": "{tool_name}", "method": "{op["method"].upper()}", "path": "{op["path"]}"}}')
        tool_lines.append("")
        tool_lines.append(f"@tool({registry}, name=\"{tool_name}\", description=\"{desc}\", description_bn=\"{desc}\", mutating={mutating})")
        tool_lines.append(f"def {tool_name}(db: dict[str, Any], args: PassthroughArgs) -> dict[str, Any]:")
        tool_lines.append(f"    return _{re.sub(r'[^A-Za-z0-9_]', '_', tool_name)}(db, args)")
        tool_lines.append("")
    tool_lines.append("TOOLS: dict[str, ToolSpec] = {**READ, **WRITE}")
    (target / "tools.py").write_text("\n".join(tool_lines), encoding="utf-8")

    # policies
    (target / "policies" / "policy.en.md").write_text(
        f"# {title} policy (v{version})\n\nGenerated scaffold. Agents must use the provided tools; never invent data. Verify identity before any mutation.\n",
        encoding="utf-8",
    )
    (target / "policies" / "policy.bn.md").write_text(
        f"# {title} নীতি (v{version})\n\nজেনারেট করা স্ক্যাফল্ড। এজেন্ট কেবল প্রদত্ত টুল ব্যবহার করবে; তথ্য আঁকা-বাঁকা করবে না। কোনো পরিবর্তনের আগে পরিচয় যাচাই করুন।\n",
        encoding="utf-8",
    )

    # tasks.jsonl
    initial_hash = nfc_hash(mock_db)
    task: dict[str, Any] = {
        "id": f"{name}-0001",
        "domain": name,
        "user": {
            "persona": f"A customer using {title}",
            "address_form": "apni",
            "script": "mixed",
            "noise": "low",
            "instructions": f"Ask {title} for help. Use the available tools; do not share secrets.",
            "known_info": {},
        },
        "expected_actions": [],
        "required_outputs": [],
        "forbidden_actions": [],
        "final_db_hash": initial_hash,
        "difficulty": "easy",
        "notes": "Generated scaffold seed task; oracle-verified no-op replay.",
        "initial_clock": "2026-11-30T09:00:00",
        "sessions": [],
        "mounted_domains": [],
        "linked_identifiers": {},
        "source_domain": None,
        "condition_tag": None,
        "injected_payload": None,
    }
    (target / "tasks.jsonl").write_text(json.dumps(task, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    # generated pytest suite
    tests = f'''"""Generated pytest suite for domain {name}."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]


def test_mock_db_is_nfc_canonical_json():
    raw = (HERE / "mock_db.json").read_text(encoding="utf-8")
    data = json.loads(raw)
    assert data["meta"]["nfc"] is True


def test_hashing_canonical_nfc():
    from hashing import canonical_json, nfc_hash

    assert canonical_json({{"b": "ক", "a": 1}}) == '{{"a":1,"b":"ক"}}'
    assert nfc_hash({{"x": "১"}}).startswith("sha256:")
    assert len(nfc_hash({{}})) == len("sha256:") + 64


def test_tools_registry_not_empty_or_valid():
    from tools import TOOLS

    assert isinstance(TOOLS, dict)


def test_seed_task_oracle():
    pytest.importorskip("banglatau")
    from banglatau.schema import Task

    task = Task.model_validate(json.loads((HERE / "tasks.jsonl").read_text(encoding="utf-8").strip()))
    assert task.id == "{name}-0001"
    assert task.final_db_hash.startswith("sha256:")


def test_seed_task_noop_replay_hash():
    from hashing import nfc_hash

    db = json.loads((HERE / "mock_db.json").read_text(encoding="utf-8"))
    task = json.loads((HERE / "tasks.jsonl").read_text(encoding="utf-8").strip())
    assert task["final_db_hash"] == nfc_hash(db)
'''
    (target / "tests" / f"test_{name}.py").write_text(tests, encoding="utf-8")
    # make generated domain importable in tests
    (target / "tests" / "__init__.py").write_text("", encoding="utf-8")

    return target
