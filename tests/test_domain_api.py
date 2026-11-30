from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError, tool
from pydantic import BaseModel


class _Args(BaseModel):
    x: int = 0


def test_tool_registers():
    reg = {}

    @tool(reg, "foo", description="d", description_bn="db", mutating=False)
    def foo(db, args: _Args):
        return {"x": args.x}

    assert "foo" in reg
    spec = reg["foo"]
    assert spec.name == "foo"
    assert spec.mutating is False
    assert True


def test_tool_requires_pydantic_annotation():
    reg = {}
    with pytest.raises(TypeError):

        @tool(reg, "bar", description="d", description_bn="db", mutating=False)
        def bar(db, args: int):
            return {}

        bar  # noqa


def test_openai_schema():
    reg = {}

    @tool(reg, "baz", description="desc", description_bn="desc_bn", mutating=True)
    def baz(db, args: _Args):
        return {}

    schema = reg["baz"].openai_schema("bn")
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "baz"
    assert schema["function"]["description"] == "desc_bn"
    assert "properties" in schema["function"]["parameters"]


def test_tool_error_is_exception():
    assert issubclass(ToolError, Exception)
