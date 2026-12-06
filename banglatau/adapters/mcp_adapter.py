"""MCP stdio client harness and external MCP agent adapter."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from banglatau.agent import AgentReply, ChatModel
from banglatau.schema import Task

__all__ = ["MCPAgentAdapter", "MCPStdioClient"]


class MCPStdioClient:
    """Minimal JSON-RPC 2.0 client communicating with an MCP server over stdio."""

    def __init__(self, command: Sequence[str], *, cwd: str | None = None) -> None:
        self.command = list(command)
        self.cwd = cwd
        self._proc: subprocess.Popen[bytes] | None = None
        self._next_id = 1

    def __enter__(self) -> MCPStdioClient:
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def start(self) -> None:
        if self._proc is not None:
            return
        self._proc = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=self.cwd,
        )

    def close(self) -> None:
        if self._proc is None:
            return
        if self._proc.stdin:
            self._proc.stdin.close()
        try:
            self._proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=3.0)
        self._proc = None

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
            raise RuntimeError("MCPStdioClient must be started before sending requests")
        req_id = self._next_id
        self._next_id += 1
        msg = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params or {},
        }
        line = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")
        self._proc.stdin.write(line)
        self._proc.stdin.flush()

        resp_line = self._proc.stdout.readline()
        if not resp_line:
            stderr = self._proc.stderr.read().decode("utf-8", errors="replace") if self._proc.stderr else ""
            raise RuntimeError(f"MCP server closed stdout unexpectedly: {stderr}")
        resp = json.loads(resp_line.decode("utf-8"))
        if "error" in resp:
            raise RuntimeError(f"MCP error {resp['error']}")
        return dict(resp.get("result") or {})

    def initialize(self) -> dict[str, Any]:
        return self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "banglatau-mcp-client", "version": "1.0"},
            },
        )

    def list_tools(self) -> list[dict[str, Any]]:
        return list(self.request("tools/list").get("tools", []))

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": arguments or {}})

    def list_resources(self) -> list[dict[str, Any]]:
        return list(self.request("resources/list").get("resources", []))

    def read_resource(self, uri: str) -> dict[str, Any]:
        return self.request("resources/read", {"uri": uri})


@dataclass
class MCPAgentAdapter:
    """Bridge between a ``ChatModel`` and domain tools discovered via MCP.

    This proves any external MCP-capable agent host can query ``tools/list``
    and ``resources/read`` over stdio and produce standard :class:`AgentReply`
    turns for the BanglaTau runner.
    """

    model: ChatModel
    domain_name: str
    condition_id: str = "C2"
    root: str | None = None
    _task: Task | None = field(default=None, init=False, repr=False)
    _tools_schema: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _policy_text: str = field(default="", init=False, repr=False)

    def reset(self, task: Task) -> None:
        self._task = task
        cmd = [
            sys.executable,
            "-m",
            "banglatau.cli",
            "serve-mcp",
            "--domain",
            self.domain_name,
            "--task-id",
            task.id,
            "--condition",
            self.condition_id,
        ]
        if self.root:
            cmd.extend(["--root", self.root])
        with MCPStdioClient(cmd) as client:
            client.initialize()
            mcp_tools = [
                t
                for t in client.list_tools()
                if not str(t.get("name", "")).startswith("banglatau_")
            ]
            self._tools_schema = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "parameters": t.get("inputSchema", {"type": "object"}),
                    },
                }
                for t in mcp_tools
            ]
            res_list = client.list_resources()
            policy_uri = next(
                (r["uri"] for r in res_list if str(r.get("uri", "")).endswith("/policy")),
                None,
            )
            if policy_uri:
                res_data = client.read_resource(policy_uri)
                contents = res_data.get("contents") or []
                self._policy_text = str(contents[0].get("text", "")) if contents else ""

    def act(self, history: list[dict[str, str]]) -> AgentReply:
        system = (
            f"You are a customer-support agent for the {self.domain_name} service.\n\n"
            f"POLICY:\n{self._policy_text}"
        )
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}, *history]
        raw = self.model.complete(messages, tools=self._tools_schema or None)
        calls: list[dict[str, Any]] = []
        for call in raw.get("tool_calls") or []:
            fn = call.get("function", call)
            raw_args = fn.get("arguments", fn.get("args", {}))
            if isinstance(raw_args, str):
                try:
                    raw_args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    raw_args = {}
            calls.append({"name": fn.get("name", ""), "args": raw_args or {}})
        return AgentReply(content=raw.get("content") or "", tool_calls=calls)
