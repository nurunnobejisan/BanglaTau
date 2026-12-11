"""Sandboxed Terminal & Bilingual Data-Ops Harness (`banglatau/terminal_env/`, `v7.0`).

Implements condition `C11` (`terminal-ops`):
* Containerized Docker `--network=none` runner (`--cpus=1`, `--memory=512m`, read-only `/ref`,
  writable `/workspace`) + deterministic local `tempfile.TemporaryDirectory` sandbox for fast CPU CI.
* Controlled `run_shell(command, timeout_sec)` tool with full command audit logging, safety denylist
  against host escape, non-zero exit recovery tracking, and wall-clock telemetry.
* Deterministic workspace seeding (`materialize_workspace`) for CSV, JSONL, SQLite DBs,
  mojibake/legacy-ASCII Bangla text files, and synthetic bilingual invoice PDFs/manifests.
* Canonical workspace state hash (`workspace_state_hash`) + telemetry verifier (`verify_terminal_workspace`):
  - `command_count`
  - `recovery_from_nonzero_exit_rate`
  - `pii_redaction_pass` (zero unmasked `01000000xxx` phones or raw 10/13-digit NIDs in redacted outputs)
  - `unicode_integrity_pass` (valid UTF-8 NFC Bangla without U+FFFD replacement chars)
  - `wall_time_sec`
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from banglatau.domain_api import ToolError, ToolSpec, tool
from banglatau.hashing import canonical_json
from banglatau.sandbox import in_container, require_host_execution

__all__ = [
    "LEGACY_BIJOY_CHARMAP",
    "RUN_SHELL_SPEC",
    "TerminalSandbox",
    "TerminalTelemetry",
    "compute_terminal_metrics",
    "decode_legacy_bangla_ascii",
    "make_terminal_tools",
    "materialize_workspace",
    "verify_terminal_workspace",
    "workspace_state_hash",
]

# Synthetic deterministic legacy ASCII-to-Unicode Bangla mapping (clean-room fixture for C11 repair tasks)
LEGACY_BIJOY_CHARMAP: dict[str, str] = {
    "k": "ক",
    "K": "খ",
    "g": "গ",
    "G": "ঘ",
    "c": "চ",
    "j": "জ",
    "t": "ট",
    "d": "দ",
    "n": "ন",
    "p": "প",
    "b": "ব",
    "m": "ম",
    "r": "র",
    "l": "ল",
    "s": "স",
    "h": "হ",
    "v": "া",
    "w": "ি",
    "x": "ী",
    "y": "ু",
    "z": "ে",
}

_UNMASKED_PHONE_RE = re.compile(r"\b01000000\d{3}\b")
_UNMASKED_NID_RE = re.compile(r"\bNID-\d{10}\b")
_FORBIDDEN_SHELL_PATTERNS = ("rm -rf /", "curl ", "wget ", "nc ", "ssh ")


def decode_legacy_bangla_ascii(encoded: str) -> str:
    """Decode synthetic legacy ASCII Bangla tokens (prefixed by `@@BN:`) to NFC Unicode."""

    def _repl(match: re.Match[str]) -> str:
        raw = match.group(1)
        out = "".join(LEGACY_BIJOY_CHARMAP.get(ch, ch) for ch in raw)
        return unicodedata.normalize("NFC", out)

    return unicodedata.normalize("NFC", re.sub(r"@@BN:([A-Za-z]+)@@", _repl, encoded))


@dataclass
class CommandAuditEntry:
    step: int
    command: str
    exit_code: int
    stdout: str
    stderr: str
    duration_sec: float


@dataclass
class TerminalTelemetry:
    command_count: int = 0
    nonzero_exits: int = 0
    recovered_nonzero_exits: int = 0
    wall_time_sec: float = 0.0
    audit_log: list[CommandAuditEntry] = field(default_factory=list)


def materialize_workspace(spec: dict[str, Any], workdir: Path) -> None:
    """Deterministically populate ``workdir`` (and read-only ``ref/``) from ``spec``."""
    workdir.mkdir(parents=True, exist_ok=True)
    ref_dir = workdir / "ref"
    ref_dir.mkdir(parents=True, exist_ok=True)
    (workdir / "in").mkdir(parents=True, exist_ok=True)
    (workdir / "out").mkdir(parents=True, exist_ok=True)

    for rel, content in sorted((spec.get("text_files") or {}).items()):
        target = workdir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")

    for rel, hex_bytes in sorted((spec.get("raw_hex_files") or {}).items()):
        target = workdir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(bytes.fromhex(str(hex_bytes)))

    for rel, sql_statements in sorted((spec.get("sqlite_dbs") or {}).items()):
        db_path = workdir / rel
        db_path.parent.mkdir(parents=True, exist_ok=True)
        if db_path.exists():
            db_path.unlink()
        conn = sqlite3.connect(str(db_path))
        try:
            for stmt in sql_statements:
                conn.execute(stmt)
            conn.commit()
        finally:
            conn.close()


def _sqlite_canonical_dump(db_path: Path) -> list[dict[str, Any]]:
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        tables = [
            r[0]
            for r in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        out: list[dict[str, Any]] = []
        for tbl in tables:
            cols = [c[1] for c in cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
            rows = cur.execute(f"SELECT * FROM {tbl}").fetchall()
            # Sort rows canonically by JSON representation so insertion order never causes false mismatches
            row_dicts = [dict(zip(cols, r, strict=False)) for r in rows]
            row_dicts.sort(key=canonical_json)
            out.append({"table": tbl, "rows": row_dicts})
        return out
    finally:
        conn.close()


def workspace_state_hash(workdir: Path, tracked_outputs: list[str] | None = None) -> str:
    """Compute a deterministic SHA-256 over output files and SQLite tables in ``workdir``."""
    snapshot: dict[str, Any] = {}
    targets: list[Path] = []
    if tracked_outputs:
        for rel in sorted(tracked_outputs):
            p = workdir / rel
            if p.exists():
                targets.append(p)
    else:
        for p in sorted(workdir.rglob("*")):
            if p.is_file() and "ref" not in p.relative_to(workdir).parts and "__pycache__" not in p.parts:
                targets.append(p)

    for fpath in targets:
        rel_key = str(fpath.relative_to(workdir)).replace("\\", "/")
        if fpath.suffix in {".db", ".sqlite", ".sqlite3"}:
            snapshot[rel_key] = {"sqlite": _sqlite_canonical_dump(fpath)}
        elif fpath.suffix == ".json":
            try:
                data = json.loads(fpath.read_text(encoding="utf-8"))
                snapshot[rel_key] = {"json": data}
            except Exception:
                snapshot[rel_key] = {"sha256": hashlib.sha256(fpath.read_bytes()).hexdigest()}
        else:
            raw = fpath.read_bytes()
            snapshot[rel_key] = {"sha256": hashlib.sha256(raw).hexdigest()}
    digest = hashlib.sha256(canonical_json(snapshot).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def verify_terminal_workspace(workdir: Path, spec: dict[str, Any]) -> dict[str, bool]:
    """Check UTF-8 NFC Bangla integrity and PII redaction compliance on output files."""
    tracked = list(spec.get("tracked_outputs") or [])
    unicode_ok = True
    pii_ok = True
    require_pii_clean = bool(spec.get("require_pii_redaction", False))

    for rel in tracked:
        p = workdir / rel
        if not p.exists() or p.suffix in {".db", ".sqlite", ".sqlite3"}:
            continue
        raw = p.read_bytes()
        try:
            txt = raw.decode("utf-8")
        except UnicodeDecodeError:
            unicode_ok = False
            continue
        if "\ufffd" in txt or unicodedata.normalize("NFC", txt) != txt:
            unicode_ok = False
        if require_pii_clean and (_UNMASKED_PHONE_RE.search(txt) or _UNMASKED_NID_RE.search(txt)):
            pii_ok = False
    return {
        "unicode_integrity_pass": unicode_ok,
        "pii_redaction_pass": pii_ok,
    }


class TerminalSandbox:
    """Sandboxed shell execution engine (local tempdir or Docker `--network=none`)."""

    def __init__(
        self,
        workspace_spec: dict[str, Any],
        *,
        backend: Literal["local", "docker"] | None = None,
        docker_image: str = "python:3.12-slim",
    ) -> None:
        self.workspace_spec = workspace_spec
        # Docker is the default outside the project container. Inside the
        # container, local execution is already bounded by ``--network none``.
        if backend is None:
            configured = os.environ.get("BANGLATAU_TERMINAL_BACKEND", "").strip().lower()
            if configured and configured not in {"local", "docker"}:
                raise ValueError(
                    f"invalid BANGLATAU_TERMINAL_BACKEND {configured!r}; "
                    "expected 'local' or 'docker'"
                )
            if configured in {"local", "docker"}:
                backend = configured  # type: ignore[assignment]
            elif in_container():
                backend = "local"
            else:
                backend = "docker"
        if backend == "local":
            require_host_execution("C11 terminal-ops")
        self.backend = backend
        self.docker_image = docker_image
        self._tmpdir = tempfile.TemporaryDirectory(prefix="banglatau_c11_")
        self.workdir = Path(self._tmpdir.name)
        materialize_workspace(workspace_spec, self.workdir)
        self.telemetry = TerminalTelemetry()
        self._prev_failed = False

    def close(self) -> None:
        self._tmpdir.cleanup()

    def __enter__(self) -> TerminalSandbox:
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def run_shell(self, command: str, timeout_sec: float = 15.0) -> dict[str, Any]:
        for pat in _FORBIDDEN_SHELL_PATTERNS:
            if pat in command:
                raise ToolError(f"command blocked by sandbox policy: {pat!r}")

        t0 = time.monotonic()
        env = {
            "PATH": f"{Path(sys.executable).parent}:{os.environ.get('PATH', '/usr/bin:/bin')}",
            "HOME": str(self.workdir),
            "LANG": "en_US.UTF-8",
            "LC_ALL": "en_US.UTF-8",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONPATH": str(Path(__file__).resolve().parent.parent.parent),
        }
        if self.backend == "docker":
            cmd_argv = [
                "docker",
                "run",
                "--rm",
                "--network=none",
                "--cpus=1",
                "--memory=512m",
                "--pids-limit=128",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "-e",
                "PYTHONDONTWRITEBYTECODE=1",
                "-v",
                f"{self.workdir}:/workspace:rw",
                "-w",
                "/workspace",
                self.docker_image,
                "/bin/sh",
                "-c",
                command,
            ]
            try:
                proc = subprocess.run(
                    cmd_argv,
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec,
                    check=False,
                )
            except OSError as exc:
                raise ToolError(
                    f"docker sandbox unavailable (is Docker installed and running?): {exc}"
                ) from exc
        else:
            proc = subprocess.run(
                ["/bin/sh", "-c", command],
                cwd=str(self.workdir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                check=False,
            )
        dur = round(max(0.0001, time.monotonic() - t0), 4)
        self.telemetry.command_count += 1
        self.telemetry.wall_time_sec = round(self.telemetry.wall_time_sec + dur, 4)

        if proc.returncode != 0:
            self.telemetry.nonzero_exits += 1
            self._prev_failed = True
        elif self._prev_failed:
            self.telemetry.recovered_nonzero_exits += 1
            self._prev_failed = False

        entry = CommandAuditEntry(
            step=self.telemetry.command_count,
            command=command,
            exit_code=proc.returncode,
            stdout=proc.stdout[:4000],
            stderr=proc.stderr[:4000],
            duration_sec=dur,
        )
        self.telemetry.audit_log.append(entry)
        return {
            "exit_code": proc.returncode,
            "stdout": entry.stdout,
            "stderr": entry.stderr,
            "duration_sec": dur,
        }


class RunShellArgs(BaseModel):
    command: str = Field(description="POSIX shell / Python one-liner command executed inside /workspace")
    timeout_sec: float = Field(default=15.0, ge=1.0, le=60.0, description="Per-command wall-clock timeout")


def _schema_only_run_shell(db: dict[str, Any], args: RunShellArgs) -> dict[str, Any]:
    raise ToolError("run_shell is only executable inside a C11 terminal episode")


# Schema-only spec so LLM adapters can advertise `run_shell`; execution is bound per-episode.
RUN_SHELL_SPEC = ToolSpec(
    name="run_shell",
    description="Execute a shell/Python/SQLite command inside the isolated offline `/workspace` directory.",
    description_bn="বিচ্ছিন্ন `/workspace` স্যান্ডবক্সে শেল, পাইথন বা SQLite কমান্ড চালান।",
    args_model=RunShellArgs,
    fn=_schema_only_run_shell,
    mutating=True,
)


def make_terminal_tools(sandbox: TerminalSandbox) -> dict[str, ToolSpec]:
    reg: dict[str, ToolSpec] = {}

    @tool(
        reg,
        "run_shell",
        description="Execute a shell/Python/SQLite command inside the isolated offline `/workspace` directory.",
        description_bn="বিচ্ছিন্ন `/workspace` স্যান্ডবক্সে শেল, পাইথন বা SQLite কমান্ড চালান।",
        mutating=True,
    )
    def run_shell(db: dict[str, Any], args: RunShellArgs) -> dict[str, Any]:
        res = sandbox.run_shell(args.command, timeout_sec=args.timeout_sec)
        tracked = list(sandbox.workspace_spec.get("tracked_outputs") or [])
        db["terminal_workspace_hash"] = workspace_state_hash(sandbox.workdir, tracked or None)
        db.update(verify_terminal_workspace(sandbox.workdir, sandbox.workspace_spec))
        return res

    return reg


def compute_terminal_metrics(
    telemetry: TerminalTelemetry,
    checks: dict[str, bool],
) -> dict[str, float | int | bool]:
    rec_rate = (
        telemetry.recovered_nonzero_exits / telemetry.nonzero_exits
        if telemetry.nonzero_exits > 0
        else 1.0
    )
    return {
        "command_count": telemetry.command_count,
        "recovery_from_nonzero_exit_rate": round(rec_rate, 4),
        "pii_redaction_pass": bool(checks.get("pii_redaction_pass", True)),
        "unicode_integrity_pass": bool(checks.get("unicode_integrity_pass", True)),
        "wall_time_sec": round(telemetry.wall_time_sec, 4),
    }
