"""Oracle runner: prove every task is solvable.

The oracle replays a task's ``expected_actions`` against a fresh copy of the
domain database using the very same tool functions the agent calls, then
hashes the resulting state and compares it with the task's ``final_db_hash``.
CI runs ``banglatau oracle --all`` so an unsolvable task can never land on
main.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from banglatau.domain_api import ToolError, ToolSpec
from banglatau.domains import Domain, list_domains, load_domain
from banglatau.hashing import db_hash, verify_hash
from banglatau.schema import Task, validate_tasks

__all__ = [
    "OracleFailure",
    "OracleResult",
    "execute_actions",
    "replay",
    "run_oracle",
    "run_oracle_all",
    "summarize",
]


@dataclass
class OracleResult:
    task_id: str
    ok: bool
    replayed_hash: str
    expected_hash: str
    tool_outputs: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "ok": self.ok,
            "replayed_hash": self.replayed_hash,
            "expected_hash": self.expected_hash,
            "error": self.error,
        }


class OracleFailure(Exception):
    """Raised when a replay cannot complete.

    Attributes:
        tool: The tool name that failed.
        message: Human-readable diagnostic message.
    """

    def __init__(self, tool: str, message: str):
        self.tool = tool
        self.message = message
        super().__init__(f"[{tool}] {message}")


def _call_tool(
    tools: dict[str, ToolSpec], tool_name: str, args: dict[str, Any], db: dict[str, Any]
) -> dict[str, Any]:
    spec = tools.get(tool_name)
    if spec is None:
        raise OracleFailure(tool_name, f"unknown tool. Available tools: {', '.join(tools.keys())}")
    try:
        parsed = spec.args_model.model_validate(args)
    except Exception as exc:
        raise OracleFailure(tool_name, f"bad arguments for {tool_name!r}: {exc}. Check that all required fields are provided and have valid values.")
    try:
        result = spec.fn(db, parsed)
    except ToolError as exc:
        raise OracleFailure(tool_name, f"tool {tool_name!r} raised a ToolError: {exc}. Check the tool's preconditions and arguments.")
    except Exception as exc:
        raise OracleFailure(tool_name, f"tool {tool_name!r} crashed with an unexpected error: {exc}. This may indicate a bug in the tool implementation.")
    if not isinstance(result, dict):
        raise OracleFailure(tool_name, f"tool {tool_name!r} must return a dict, got {type(result).__name__}. Check the tool's return value.")
    return result


def execute_actions(
    task: Task, domain: Domain
) -> tuple[dict[str, Any], list[dict[str, Any]], str | None]:
    """Run ``task.expected_actions`` on a fresh DB.

    Returns ``(final_db, tool_outputs, error)`` without any hash comparison —
    used by both the oracle and the task generators (which *compute* the hash).
    """
    db = domain.fresh_db()
    outputs: list[dict[str, Any]] = []
    try:
        for action in task.expected_actions:
            result = _call_tool(domain.tools, action.tool, action.args, db)
            outputs.append({"tool": action.tool, "args": action.args, "result": result})
    except OracleFailure as exc:
        return db, outputs, str(exc)
    return db, outputs, None


def replay(task: Task, domain: Domain) -> OracleResult:
    """Replay ``task.expected_actions`` and compare against ``final_db_hash``."""
    db, outputs, error = execute_actions(task, domain)
    expected_hash = task.final_db_hash
    if error is not None:
        return OracleResult(
            task_id=task.id,
            ok=False,
            replayed_hash=db_hash(db),
            expected_hash=expected_hash,
            tool_outputs=outputs,
            error=error,
        )
    actual = db_hash(db)
    ok = verify_hash(db, expected_hash)
    return OracleResult(
        task_id=task.id,
        ok=ok,
        replayed_hash=actual,
        expected_hash=expected_hash,
        tool_outputs=outputs,
        error=None if ok else "replayed DB hash does not match final_db_hash",
    )


def run_oracle(domain_name: str, root: Any = None) -> list[OracleResult]:
    """Run the oracle over every task of one domain."""
    domain = load_domain(domain_name, root=root)
    return [replay(task, domain) for task in domain.tasks]


def run_oracle_all(root: Any = None) -> dict[str, list[OracleResult]]:
    """Run the oracle over every task of every domain (plus schema validation)."""
    # Schema validation first: a malformed task file must fail loudly.
    validate_tasks(root=root)
    report: dict[str, list[OracleResult]] = {}
    for name in list_domains(root=root):
        report[name] = run_oracle(name, root=root)
    return report


def summarize(report: dict[str, list[OracleResult]]) -> dict[str, Any]:
    total = sum(len(v) for v in report.values())
    failed = [r for results in report.values() for r in results if not r.ok]
    return {
        "domains": {k: {"total": len(v), "failed": sum(1 for r in v if not r.ok)} for k, v in report.items()},
        "total_tasks": total,
        "failed_tasks": len(failed),
        "failures": [r.as_dict() for r in failed],
        "ok": not failed,
    }
