"""Native MCP (Model Context Protocol) server for BanglaTau task sandboxes.

Exposes any BanglaTau domain/task sandbox over standard JSON-RPC 2.0 stdio
(supporting both newline-delimited JSON and ``Content-Length`` framed packets):

* ``initialize`` / ``ping``
* ``tools/list`` & ``tools/call`` (all domain tools + ``banglatau_reset_episode`` + ``banglatau_state_hash``)
* ``resources/list`` & ``resources/read`` (domain policy document + live episode state hash)

Zero external MCP runtime dependency is required in the core package.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, BinaryIO

from banglatau import __version__
from banglatau.conditions import Condition, get_condition
from banglatau.domain_api import ToolError, ToolSpec
from banglatau.domains import Domain, load_domain
from banglatau.hashing import joint_state_hash
from banglatau.schema import Task
from banglatau.scoring import ToolCall

__all__ = [
    "MCPTaskServer",
    "serve_mcp",
]

MCP_PROTOCOL_VERSION = "2024-11-05"


class MCPTaskServer:
    """In-memory state machine for a single BanglaTau MCP task session."""

    def __init__(
        self,
        domain_name: str,
        *,
        task_id: str | None = None,
        condition_id: str = "C2",
        root: Path | None = None,
    ) -> None:
        self.domain: Domain = load_domain(domain_name, root=root)
        self.condition: Condition = get_condition(condition_id)
        self.task: Task | None = self._resolve_task(task_id)
        self.db: dict[str, Any] = {}
        self.user_state: dict[str, Any] | None = None
        self.tool_calls: list[ToolCall] = []
        self.reset_episode()

    def _resolve_task(self, task_id: str | None) -> Task | None:
        if task_id is None:
            return self.domain.tasks[0] if self.domain.tasks else None
        for task in self.domain.tasks:
            if task.id == task_id:
                return task
        raise KeyError(f"unknown task {task_id!r} in domain {self.domain.name!r}")

    def reset_episode(self) -> dict[str, Any]:
        """Reset sandbox state to fresh initial ``db`` (and ``user_state`` if dual)."""
        self.db = self.domain.fresh_db()
        is_dual = bool(
            self.task
            and (
                self.task.dual_control
                or self.task.expected_user_actions
                or self.task.user_device_state is not None
            )
        )
        override = self.task.user_device_state if self.task else None
        self.user_state = self.domain.fresh_user_state(override) if is_dual else None
        self.tool_calls = []
        return {
            "ok": True,
            "domain": self.domain.name,
            "task_id": self.task.id if self.task else None,
            "condition": self.condition.id,
            "state_hash": self.state_hash(),
        }

    def state_hash(self) -> str:
        """Compute canonical SHA-256 hash of the current sandbox state."""
        return joint_state_hash(self.db, self.user_state)

    def _tool_schema(self, spec: ToolSpec) -> dict[str, Any]:
        lang = self.condition.tool_desc_lang
        desc = spec.description_bn if (lang == "bn" and spec.description_bn) else spec.description
        return {
            "name": spec.name,
            "description": desc,
            "inputSchema": spec.args_model.model_json_schema(),
        }

    def list_tools(self) -> list[dict[str, Any]]:
        tools = [self._tool_schema(spec) for spec in self.domain.tools.values()]
        tools.extend(
            [
                {
                    "name": "banglatau_reset_episode",
                    "description": "Reset the BanglaTau sandbox DB to its initial state and return its SHA-256 hash.",
                    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
                },
                {
                    "name": "banglatau_state_hash",
                    "description": "Inspect the current deterministic SHA-256 state hash of the sandbox.",
                    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
                },
            ]
        )
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        args = dict(arguments or {})
        if name == "banglatau_reset_episode":
            payload = self.reset_episode()
            return {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
        if name == "banglatau_state_hash":
            payload = {
                "state_hash": self.state_hash(),
                "expected_final_hash": self.task.final_db_hash if self.task else None,
                "tool_calls": len(self.tool_calls),
            }
            return {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}

        spec = self.domain.tools.get(name)
        if spec is None:
            err = f"Error: unknown tool {name!r}"
            self.tool_calls.append(ToolCall(name=name, args=args, error=err))
            return {"content": [{"type": "text", "text": err}], "isError": True}
        try:
            parsed = spec.args_model.model_validate(args)
            result = spec.fn(self.db, parsed)
        except ToolError as exc:
            err = f"Error: {exc}"
            self.tool_calls.append(ToolCall(name=name, args=args, error=str(exc)))
            return {"content": [{"type": "text", "text": err}], "isError": True}
        except Exception as exc:
            err = f"Error: {exc}"
            self.tool_calls.append(ToolCall(name=name, args=args, error=str(exc)))
            return {"content": [{"type": "text", "text": err}], "isError": True}

        self.tool_calls.append(ToolCall(name=name, args=args, result=result))
        return {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
            "isError": False,
        }

    def list_resources(self) -> list[dict[str, Any]]:
        task_id = self.task.id if self.task else "default"
        return [
            {
                "uri": f"banglatau://domain/{self.domain.name}/policy",
                "name": f"{self.domain.name} policy ({self.condition.policy_lang})",
                "mimeType": "text/markdown",
            },
            {
                "uri": f"banglatau://task/{task_id}/state",
                "name": f"{task_id} sandbox state",
                "mimeType": "application/json",
            },
        ]

    def read_resource(self, uri: str) -> dict[str, Any]:
        policy_uri = f"banglatau://domain/{self.domain.name}/policy"
        task_id = self.task.id if self.task else "default"
        state_uri = f"banglatau://task/{task_id}/state"
        if uri == policy_uri:
            text = (
                self.domain.policy_bn
                if self.condition.policy_lang == "bn"
                else self.domain.policy_en
            )
            return {
                "contents": [
                    {"uri": uri, "mimeType": "text/markdown", "text": text},
                ]
            }
        if uri == state_uri:
            payload = {
                "domain": self.domain.name,
                "task_id": task_id,
                "condition": self.condition.id,
                "state_hash": self.state_hash(),
                "expected_final_hash": self.task.final_db_hash if self.task else None,
                "dual_control": bool(self.task and self.task.dual_control),
            }
            return {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": json.dumps(payload, ensure_ascii=False),
                    }
                ]
            }
        raise KeyError(f"unknown resource URI: {uri!r}")

    def handle_request(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = str(msg.get("method", ""))
        req_id = msg.get("id")
        params = msg.get("params") or {}

        if method == "notifications/initialized" or req_id is None:
            return None

        try:
            if method == "initialize":
                result: dict[str, Any] = {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "banglatau-mcp", "version": __version__},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self.list_tools()}
            elif method == "tools/call":
                result = self.call_tool(
                    str(params.get("name", "")),
                    params.get("arguments"),
                )
            elif method == "resources/list":
                result = {"resources": self.list_resources()}
            elif method == "resources/read":
                result = self.read_resource(str(params.get("uri", "")))
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except KeyError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": str(exc)},
            }
        except Exception as exc:  # pragma: no cover - defensive
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": str(exc)},
            }

    def serve_stdio(
        self,
        in_stream: BinaryIO | None = None,
        out_stream: BinaryIO | None = None,
    ) -> None:
        """Serve JSON-RPC 2.0 requests over stdin/stdout (NDJSON & Content-Length)."""
        inp = in_stream or sys.stdin.buffer
        out = out_stream or sys.stdout.buffer

        while True:
            raw_line = inp.readline()
            if not raw_line:
                break
            line = raw_line.strip()
            if not line:
                continue
            framed = False
            if line.lower().startswith(b"content-length:"):
                framed = True
                length = int(line.split(b":", 1)[1].strip())
                while True:
                    hdr = inp.readline()
                    if not hdr or hdr in (b"\r\n", b"\n"):
                        break
                body = inp.read(length)
            else:
                body = line
            try:
                msg = json.loads(body.decode("utf-8"))
            except json.JSONDecodeError as exc:
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
                _write_packet(out, err_resp, framed=framed)
                continue
            resp = self.handle_request(msg)
            if resp is not None:
                _write_packet(out, resp, framed=framed)


def _write_packet(out: BinaryIO, payload: dict[str, Any], *, framed: bool) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if framed:
        header = f"Content-Length: {len(data)}\r\n\r\n".encode("ascii")
        out.write(header + data)
    else:
        out.write(data + b"\n")
    out.flush()


def serve_mcp(
    domain: str,
    *,
    task_id: str | None = None,
    condition: str = "C2",
    root: Path | None = None,
) -> MCPTaskServer:
    """Create and run the blocking stdio MCP server for one task."""
    server = MCPTaskServer(domain, task_id=task_id, condition_id=condition, root=root)
    server.serve_stdio()
    return server
