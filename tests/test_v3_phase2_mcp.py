"""Tests for v3.0 Phase 2: Native MCP Server & External Agent Harness."""

from __future__ import annotations

import io
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from banglatau.adapters import (
    AgentAdapter,
    MCPAgentAdapter,
    MCPStdioClient,
    OpenAIHTTPAdapter,
    OpenAIHTTPChatModel,
)
from banglatau.agent import RateLimitExhausted
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.mcp_server import MCPTaskServer


def test_mcp_server_in_memory_tools_resources_and_reset() -> None:
    srv_en = MCPTaskServer("mfs", task_id="mfs-0001", condition_id="C0")
    srv_bn = MCPTaskServer("mfs", task_id="mfs-0001", condition_id="C3")

    init = srv_en.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init is not None
    assert init["result"]["serverInfo"]["name"] == "banglatau-mcp"

    tools_en = {t["name"]: t for t in srv_en.list_tools()}
    tools_bn = {t["name"]: t for t in srv_bn.list_tools()}
    assert "send_money" in tools_en
    assert "banglatau_reset_episode" in tools_en
    assert "banglatau_state_hash" in tools_en
    assert tools_en["send_money"]["description"] != tools_bn["send_money"]["description"]

    h0 = srv_en.state_hash()
    bad = srv_en.call_tool("no_such_tool", {})
    assert bad["isError"] is True

    ok = srv_en.call_tool("get_balance", {"phone": "01000000101"})
    assert ok["isError"] is False
    assert "15400" in ok["content"][0]["text"]

    # Mutate state and verify reset restores exact initial hash
    srv_en.call_tool(
        "send_money",
        {
            "from_phone": "01000000101",
            "to_phone": "01000000102",
            "amount": 500,
            "nid_last4": "4821",
            "dob": "1991-04-12",
        },
    )
    h_mut = srv_en.state_hash()
    assert h_mut != h0
    srv_en.call_tool("banglatau_reset_episode", {})
    assert srv_en.state_hash() == h0

    resources = srv_en.list_resources()
    uris = {r["uri"] for r in resources}
    assert "banglatau://domain/mfs/policy" in uris
    assert "banglatau://task/mfs-0001/state" in uris
    pol_bn = srv_bn.read_resource("banglatau://domain/mfs/policy")["contents"][0]["text"]
    assert "টাকাপে" in pol_bn or "শাপলা" in pol_bn


def test_mcp_stdio_content_length_and_ndjson_framing() -> None:
    srv = MCPTaskServer("mfs", task_id="mfs-0001", condition_id="C2")
    req_bytes = json.dumps({"jsonrpc": "2.0", "id": 7, "method": "ping"}).encode("utf-8")
    framed_in = io.BytesIO(
        f"Content-Length: {len(req_bytes)}\r\n\r\n".encode("ascii") + req_bytes
    )
    framed_out = io.BytesIO()
    srv.serve_stdio(framed_in, framed_out)
    raw = framed_out.getvalue().decode("utf-8")
    assert raw.startswith("Content-Length:")
    body = json.loads(raw.split("\r\n\r\n", 1)[1])
    assert body["id"] == 7
    assert body["result"] == {}


def test_mcp_subprocess_end_to_end() -> None:
    cmd = [
        sys.executable,
        "-m",
        "banglatau.cli",
        "serve-mcp",
        "--domain",
        "mfs",
        "--task-id",
        "mfs-0001",
        "--condition",
        "C2",
    ]
    with MCPStdioClient(cmd) as client:
        init = client.initialize()
        assert init["serverInfo"]["name"] == "banglatau-mcp"
        tools = client.list_tools()
        assert any(t["name"] == "verify_identity" for t in tools)
        bal = client.call_tool("get_balance", {"phone": "01000000101"})
        assert "15400" in bal["content"][0]["text"]
        h_info = json.loads(client.call_tool("banglatau_state_hash")["content"][0]["text"])
        assert h_info["state_hash"].startswith("sha256:")
        res = client.read_resource("banglatau://domain/mfs/policy")
        assert "Shapla Pay" in res["contents"][0]["text"]


def test_mcp_agent_adapter_discovers_tools() -> None:
    class _StubModel:
        model_id = "stub/model"

        def complete(
            self,
            messages: list[dict[str, Any]],
            tools: list[dict[str, Any]] | None = None,
            temperature: float = 0.0,
        ) -> dict[str, Any]:
            assert tools and len(tools) >= 5
            return {
                "content": "Checking balance now.",
                "tool_calls": [{"name": "get_balance", "args": {"phone": "01000000101"}}],
            }

    mfs = load_domain("mfs")
    adapter = MCPAgentAdapter(model=_StubModel(), domain_name="mfs", condition_id="C2")
    assert isinstance(adapter, AgentAdapter)
    adapter.reset(mfs.tasks[0])
    reply = adapter.act([{"role": "user", "content": "amar balance koto?"}])
    assert reply.tool_calls == [{"name": "get_balance", "args": {"phone": "01000000101"}}]


def test_openai_http_adapter_and_error_mapping() -> None:
    state = {"status": 200}

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            if state["status"] == 429:
                self.send_response(429)
                self.end_headers()
                return
            body = json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": "Looking it up.",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "get_balance",
                                            "arguments": '{"phone": "01000000101"}',
                                        },
                                    }
                                ],
                            }
                        }
                    ],
                    "usage": {"total_tokens": 42},
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        mfs = load_domain("mfs")
        chat = OpenAIHTTPChatModel(model_id="local-qwen", base_url=f"http://127.0.0.1:{port}/v1")
        adapter = OpenAIHTTPAdapter(model=chat, domain=mfs, condition=get_condition("C0"))
        assert isinstance(adapter, AgentAdapter)
        adapter.reset(mfs.tasks[0])
        reply = adapter.act([{"role": "user", "content": "Check my balance"}])
        assert reply.tool_calls == [{"name": "get_balance", "args": {"phone": "01000000101"}}]
        assert chat.total_tokens == 42

        state["status"] = 429
        with pytest.raises(RateLimitExhausted):
            adapter.act([{"role": "user", "content": "Retry"}])
    finally:
        server.shutdown()
        server.server_close()
