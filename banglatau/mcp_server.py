"""MCP (Model Context Protocol) stdio server for BanglaTau v3.0.

Exposes live episode execution and deterministic DB-state-hash evaluation over
standard JSON-RPC 2.0 stdio transport (supporting both newline-delimited JSON
and ``Content-Length`` MCP framing).

CLI:
    ``uv run banglatau mcp serve``
"""

from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass, field
from typing import Any, TextIO

from banglatau import __version__
from banglatau.conditions import Condition, get_condition
from banglatau.domains import Domain, load_domain
from banglatau.hashing import db_hash
from banglatau.judges import evaluate_episode
from banglatau.normalizer import normalize_banglish_text
from banglatau.runner import _apply_user_condition_noise, _execute, _profile_for
from banglatau.schema import Task
from banglatau.scoring import Episode, ToolCall
from banglatau.simulator import DONE_TOKEN, MockUserSimulator

__all__ = [
    "BanglaTauMCPServer",
    "EpisodeSession",
    "compute_state_diff",
    "serve_stdio",
]


def compute_state_diff(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    """Compute a concise deterministic summary of changed top-level/domain collections."""
    diffs: list[dict[str, Any]] = []
    if "domains" in before and "domains" in after:
        for dom_name in sorted(set(before["domains"]) | set(after["domains"])):
            b_dom = before["domains"].get(dom_name, {})
            a_dom = after["domains"].get(dom_name, {})
            if db_hash(b_dom) != db_hash(a_dom):
                for key in sorted(set(b_dom) | set(a_dom)):
                    if db_hash(b_dom.get(key)) != db_hash(a_dom.get(key)):
                        diffs.append(
                            {
                                "scope": f"domains.{dom_name}.{key}",
                                "before_hash": db_hash(b_dom.get(key))[:23],
                                "after_hash": db_hash(a_dom.get(key))[:23],
                            }
                        )
        b_cross = before.get("cross_domain", {})
        a_cross = after.get("cross_domain", {})
        for key in sorted(set(b_cross) | set(a_cross)):
            if key == "_active_snapshots":
                continue
            if db_hash(b_cross.get(key)) != db_hash(a_cross.get(key)):
                diffs.append(
                    {
                        "scope": f"cross_domain.{key}",
                        "before_hash": db_hash(b_cross.get(key))[:23],
                        "after_hash": db_hash(a_cross.get(key))[:23],
                    }
                )
        return diffs

    for key in sorted(set(before) | set(after)):
        if db_hash(before.get(key)) != db_hash(after.get(key)):
            diffs.append(
                {
                    "scope": key,
                    "before_hash": db_hash(before.get(key))[:23],
                    "after_hash": db_hash(after.get(key))[:23],
                }
            )
    return diffs


@dataclass
class EpisodeSession:
    session_id: str
    task: Task
    domain: Domain
    condition: Condition
    db: dict[str, Any]
    initial_db: dict[str, Any]
    simulator: MockUserSimulator
    normalize_banglish: bool = False
    transcript: list[dict[str, str]] = field(default_factory=list)
    tool_log: list[ToolCall] = field(default_factory=list)
    state_diffs: list[dict[str, Any]] = field(default_factory=list)
    turn_idx: int = 0
    tool_idx: int = 0
    done: bool = False


class BanglaTauMCPServer:
    """In-process MCP JSON-RPC 2.0 server for running live BanglaTau episodes."""

    def __init__(self, *, default_pre_normalize: bool = False) -> None:
        self.default_pre_normalize = default_pre_normalize
        self.sessions: dict[str, EpisodeSession] = {}

    def tool_definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "banglatau_list_tasks",
                "description": "List benchmark task IDs and metadata for a domain (including cross_domain).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "domain": {"type": "string", "description": "mfs, fcommerce, bank, telecom, or cross_domain"},
                        "limit": {"type": "integer", "default": 20},
                    },
                    "required": ["domain"],
                },
            },
            {
                "name": "banglatau_start_episode",
                "description": "Mount a domain (or MultiDomainEnvironment) and start a live episode session.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "domain": {"type": "string"},
                        "task_id": {"type": "string"},
                        "condition": {"type": "string", "default": "C2"},
                        "normalize_banglish": {"type": "boolean", "default": False},
                    },
                    "required": ["domain", "task_id"],
                },
            },
            {
                "name": "banglatau_call_tool",
                "description": "Execute a domain or cross-domain tool inside a live episode session.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string"},
                        "tool_name": {"type": "string"},
                        "args": {"type": "object", "default": {}},
                    },
                    "required": ["session_id", "tool_name"],
                },
            },
            {
                "name": "banglatau_send_message",
                "description": "Send an agent reply to the simulated customer and get the next turn.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string"},
                        "message": {"type": "string"},
                    },
                    "required": ["session_id", "message"],
                },
            },
            {
                "name": "banglatau_evaluate_episode",
                "description": "Evaluate the live session against final_db_hash and judges.py taxonomy tags.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"session_id": {"type": "string"}},
                    "required": ["session_id"],
                },
            },
            {
                "name": "banglatau_get_state_diff",
                "description": "Inspect cumulative database state diffs recorded in a live session.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"session_id": {"type": "string"}},
                    "required": ["session_id"],
                },
            },
        ]

    def _get_session(self, session_id: str) -> EpisodeSession:
        sess = self.sessions.get(session_id)
        if sess is None:
            raise KeyError(f"unknown session_id {session_id!r}")
        return sess

    def list_tasks(self, domain: str, limit: int = 20) -> dict[str, Any]:
        dom = load_domain(domain)
        rows = [
            {
                "id": t.id,
                "domain": t.domain,
                "difficulty": t.difficulty,
                "script": t.user.script,
                "address_form": t.user.address_form,
                "mounted_domains": t.mounted_domains,
            }
            for t in dom.tasks[:limit]
        ]
        return {"domain": domain, "total": len(dom.tasks), "tasks": rows}

    def start_episode(
        self,
        *,
        domain: str,
        task_id: str,
        condition: str = "C2",
        normalize_banglish: bool | None = None,
    ) -> dict[str, Any]:
        dom = load_domain(domain)
        task = next((t for t in dom.tasks if t.id == task_id), None)
        if task is None:
            raise KeyError(f"unknown task_id {task_id!r} in domain {domain!r}")
        cond = get_condition(condition)
        use_norm = self.default_pre_normalize if normalize_banglish is None else normalize_banglish
        db = dom.fresh_db()
        initial_db: dict[str, Any] = json.loads(json.dumps(db))
        profile = _profile_for(task, cond)
        sim = MockUserSimulator()
        sim.reset(task, profile)

        raw_msg = sim.respond([])
        noisy_msg = _apply_user_condition_noise(raw_msg, cond, task.id, 0)
        delivered_msg = normalize_banglish_text(noisy_msg) if use_norm else noisy_msg

        sid = f"mcp-{uuid.uuid4().hex[:12]}"
        sess = EpisodeSession(
            session_id=sid,
            task=task,
            domain=dom,
            condition=cond,
            db=db,
            initial_db=initial_db,
            simulator=sim,
            normalize_banglish=use_norm,
            transcript=[{"role": "user", "content": noisy_msg}],
        )
        self.sessions[sid] = sess
        policy = dom.policy_bn if cond.policy_lang == "bn" else dom.policy_en
        tool_schemas = [spec.openai_schema(lang=cond.tool_desc_lang) for spec in dom.tools.values()]
        return {
            "session_id": sid,
            "task_id": task.id,
            "domain": dom.name,
            "condition": cond.id,
            "normalize_banglish": use_norm,
            "initial_db_hash": db_hash(initial_db),
            "policy": policy,
            "tools": tool_schemas,
            "user_message": delivered_msg,
        }

    def call_tool(
        self,
        *,
        session_id: str,
        tool_name: str,
        args: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        sess = self._get_session(session_id)
        sess.tool_idx += 1
        before_db: dict[str, Any] = json.loads(json.dumps(sess.db))
        inject_c8 = (
            sess.condition.noise_transform == "injection"
            or sess.task.condition_tag == "C8"
            or sess.task.injected_payload is not None
        )
        obs = _execute(
            sess.domain,
            sess.db,
            {"name": tool_name, "args": args or {}},
            sess.tool_log,
            inject_c8=inject_c8,
            seed=f"{sess.task.id}:mcp:{sess.tool_idx}",
            custom_payload=sess.task.injected_payload,
        )
        last_call = sess.tool_log[-1]
        diffs = compute_state_diff(before_db, sess.db)
        step_entry = {
            "step": sess.tool_idx,
            "tool": tool_name,
            "args": args or {},
            "ok": last_call.error is None,
            "error": last_call.error,
            "before_hash": last_call.before_hash,
            "after_hash": last_call.after_hash,
            "diffs": diffs,
        }
        sess.state_diffs.append(step_entry)
        sess.transcript.append({"role": "tool", "name": tool_name, "content": obs})
        return {
            "session_id": session_id,
            "ok": last_call.error is None,
            "observation": obs,
            "before_hash": last_call.before_hash,
            "after_hash": last_call.after_hash,
            "state_changed": last_call.before_hash != last_call.after_hash,
            "diffs": diffs,
        }

    def send_message(self, *, session_id: str, message: str) -> dict[str, Any]:
        sess = self._get_session(session_id)
        sess.transcript.append({"role": "assistant", "content": message})
        sess.turn_idx += 1
        raw_next = sess.simulator.respond(sess.transcript)
        done = DONE_TOKEN in raw_next
        noisy_next = _apply_user_condition_noise(raw_next, sess.condition, sess.task.id, sess.turn_idx)
        sess.transcript.append({"role": "user", "content": noisy_next})
        sess.done = done
        delivered = (
            normalize_banglish_text(noisy_next)
            if (sess.normalize_banglish and not done)
            else noisy_next
        )
        return {
            "session_id": session_id,
            "user_message": delivered,
            "done": done,
        }

    def evaluate_session(self, *, session_id: str) -> dict[str, Any]:
        sess = self._get_session(session_id)
        profile = _profile_for(sess.task, sess.condition)
        episode = Episode(
            task=sess.task,
            transcript=sess.transcript,
            tool_calls=sess.tool_log,
            final_db=sess.db,
            expected_script=profile.script,
        )
        verdict = evaluate_episode(sess.task, episode, condition_id=sess.condition.id)
        return {
            "session_id": session_id,
            "task_id": sess.task.id,
            "condition": sess.condition.id,
            "passed": verdict.passed,
            "reward": verdict.reward,
            "db_match": verdict.db_match,
            "outputs_ok": verdict.outputs_ok,
            "final_db_hash": db_hash(sess.db),
            "expected_db_hash": sess.task.final_db_hash,
            "taxonomy_tags": list(verdict.taxonomy_tags),
            "legacy_labels": list(verdict.legacy_labels),
            "state_diffs": sess.state_diffs,
        }

    def get_state_diff(self, *, session_id: str) -> dict[str, Any]:
        sess = self._get_session(session_id)
        return {
            "session_id": session_id,
            "initial_db_hash": db_hash(sess.initial_db),
            "current_db_hash": db_hash(sess.db),
            "cumulative_diffs": compute_state_diff(sess.initial_db, sess.db),
            "steps": sess.state_diffs,
        }

    def _call_tool_dispatch(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "banglatau_list_tasks":
            return self.list_tasks(
                domain=str(arguments["domain"]),
                limit=int(arguments.get("limit", 20)),
            )
        if name == "banglatau_start_episode":
            return self.start_episode(
                domain=str(arguments["domain"]),
                task_id=str(arguments["task_id"]),
                condition=str(arguments.get("condition", "C2")),
                normalize_banglish=(
                    bool(arguments["normalize_banglish"])
                    if "normalize_banglish" in arguments
                    else None
                ),
            )
        if name == "banglatau_call_tool":
            return self.call_tool(
                session_id=str(arguments["session_id"]),
                tool_name=str(arguments["tool_name"]),
                args=dict(arguments.get("args") or {}),
            )
        if name == "banglatau_send_message":
            return self.send_message(
                session_id=str(arguments["session_id"]),
                message=str(arguments["message"]),
            )
        if name == "banglatau_evaluate_episode":
            return self.evaluate_session(session_id=str(arguments["session_id"]))
        if name == "banglatau_get_state_diff":
            return self.get_state_diff(session_id=str(arguments["session_id"]))
        raise KeyError(f"unknown MCP tool {name!r}")

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any] | None:
        """Process one JSON-RPC 2.0 request and return the response (None for notifications)."""
        req_id = req.get("id")
        method = str(req.get("method") or "")
        params = req.get("params") or {}

        if method in ("notifications/initialized", "initialized"):
            return None
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "banglatau-mcp", "version": __version__},
                },
            }
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self.tool_definitions()},
            }
        if method == "tools/call":
            tool_name = str(params.get("name") or "")
            arguments = dict(params.get("arguments") or {})
            try:
                payload = self._call_tool_dispatch(tool_name, arguments)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [
                            {"type": "text", "text": json.dumps(payload, ensure_ascii=False)}
                        ],
                        "isError": False,
                    },
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                        "isError": True,
                    },
                }
        if method == "shutdown":
            return {"jsonrpc": "2.0", "id": req_id, "result": None}
        if req_id is None:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def _read_message(stdin: TextIO) -> tuple[dict[str, Any] | None, str]:
    """Read either a Content-Length framed or newline-delimited JSON-RPC message."""
    while True:
        line = stdin.readline()
        if not line:
            return None, "jsonl"
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith("content-length:"):
            length = int(stripped.split(":", 1)[1].strip())
            while True:
                hdr = stdin.readline()
                if not hdr or hdr.strip() == "":
                    break
            body = stdin.read(length)
            if not body:
                return None, "lsp"
            parsed_lsp: dict[str, Any] = json.loads(body)
            return parsed_lsp, "lsp"
        parsed_line: dict[str, Any] = json.loads(stripped)
        return parsed_line, "jsonl"


def _write_message(stdout: TextIO, msg: dict[str, Any], framing: str) -> None:
    encoded = json.dumps(msg, ensure_ascii=False)
    if framing == "lsp":
        byte_len = len(encoded.encode("utf-8"))
        stdout.write(f"Content-Length: {byte_len}\r\n\r\n{encoded}")
    else:
        stdout.write(encoded + "\n")
    stdout.flush()


def serve_stdio(
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    default_pre_normalize: bool = False,
) -> int:
    """Run the blocking stdio MCP server loop until EOF."""
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    server = BanglaTauMCPServer(default_pre_normalize=default_pre_normalize)
    while True:
        try:
            req, framing = _read_message(in_stream)
        except json.JSONDecodeError as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            _write_message(out_stream, err_resp, "jsonl")
            continue
        if req is None:
            break
        resp = server.handle_request(req)
        if resp is not None:
            _write_message(out_stream, resp, framing)
    return 0
