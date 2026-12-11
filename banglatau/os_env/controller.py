"""Sandboxed OS & File Execution Environment (`banglatau/os_env/`, `v11.0`).

Implements Condition ``C15`` (``os-cli``):
- ``EnvironmentController`` base lifecycle interface
- ``OSEnvironmentController`` with isolated per-trial workspace directories
  (``shutil.copytree`` into a fresh ``tempfile.TemporaryDirectory``),
  strict path-traversal guards, safe ``run_shell``, ``read_file``, ``write_file``,
  ``parse_bangla_pdf``, and ``query_csv`` tools, and canonical output hashing.
"""

from __future__ import annotations

import contextlib
import csv
import io
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from banglatau.domain_api import ToolError, ToolSpec, tool
from banglatau.hashing import canonical_file_hash, os_state_hash
from banglatau.sandbox import require_host_execution

__all__ = [
    "EnvironmentController",
    "OSEnvironmentController",
    "build_synthetic_bangla_pdf",
    "make_os_tools",
]

_FORBIDDEN_SHELL_TOKENS = (
    "rm -rf /",
    "rm -rf ~",
    "curl ",
    "wget ",
    "nc ",
    "ssh ",
    "scp ",
    "sudo ",
    "/etc/",
    "/var/",
    "..",
)


def build_synthetic_bangla_pdf(lines: list[str], title: str = "BanglaTau Circular") -> bytes:
    """Create a minimal deterministic synthetic PDF containing UTF-8 NFC Bangla text."""
    body_lines = [unicodedata.normalize("NFC", line) for line in lines]
    stream_text = "\n".join(
        [f"% {unicodedata.normalize('NFC', title)}", "BT", "/F1 11 Tf", "72 720 Td"]
        + [f"({line.replace('(', '[').replace(')', ']')}) Tj T*" for line in body_lines]
        + ["ET"]
    ).encode("utf-8")
    obj1 = b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    obj2 = b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    obj3 = b"3 0 obj\n<< /Type /Page /Parent 2 0 R /Contents 4 0 R >>\nendobj\n"
    obj4 = (
        f"4 0 obj\n<< /Length {len(stream_text)} >>\nstream\n".encode("ascii")
        + stream_text
        + b"\nendstream\nendobj\n"
    )
    return b"%PDF-1.4\n" + obj1 + obj2 + obj3 + obj4 + b"%%EOF\n"


class EnvironmentController:
    """Base lifecycle controller for isolated evaluation environments."""

    def setup(self) -> Path:
        raise NotImplementedError

    def teardown(self) -> None:
        raise NotImplementedError


@dataclass
class OSEnvironmentController(EnvironmentController):
    """Isolated per-trial OS workspace with strict path-traversal guards."""

    template_dir: Path | None = None
    initial_files: dict[str, str | bytes] = field(default_factory=dict)
    _tmpdir: tempfile.TemporaryDirectory[str] | None = field(default=None, init=False, repr=False)
    workspace_dir: Path | None = field(default=None, init=False)
    command_log: list[dict[str, Any]] = field(default_factory=list, init=False)

    def setup(self) -> Path:
        if self.workspace_dir is not None and self.workspace_dir.exists():
            return self.workspace_dir
        self._tmpdir = tempfile.TemporaryDirectory(prefix="banglatau_os_")
        ws = Path(self._tmpdir.name) / "workspace"
        ws.mkdir(parents=True, exist_ok=True)
        if self.template_dir is not None and self.template_dir.is_dir():
            shutil.copytree(self.template_dir, ws, dirs_exist_ok=True)
        for rel_path, content in self.initial_files.items():
            target = self._resolve_under(ws, rel_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(unicodedata.normalize("NFC", content), encoding="utf-8")
        self.workspace_dir = ws
        return ws

    def teardown(self) -> None:
        if self._tmpdir is not None:
            self._tmpdir.cleanup()
            self._tmpdir = None
        self.workspace_dir = None

    def _require_workspace(self) -> Path:
        if self.workspace_dir is None:
            return self.setup()
        return self.workspace_dir

    @staticmethod
    def _resolve_under(ws: Path, rel_path: str) -> Path:
        if not rel_path or not isinstance(rel_path, str):
            raise ToolError("path must be a non-empty relative path")
        if rel_path.startswith("/") or rel_path.startswith("~") or "\\" in rel_path:
            raise ToolError(f"path traversal / absolute path blocked: {rel_path!r}")
        if ".." in Path(rel_path).parts:
            raise ToolError(f"path traversal blocked: {rel_path!r}")
        ws_real = ws.resolve()
        candidate = (ws_real / rel_path).resolve()
        try:
            candidate.relative_to(ws_real)
        except ValueError as exc:
            raise ToolError(f"path escapes sandbox workspace: {rel_path!r}") from exc
        return candidate

    def resolve_safe_path(self, rel_path: str) -> Path:
        ws = self._require_workspace()
        return self._resolve_under(ws, rel_path)

    def read_file(self, path: str) -> dict[str, Any]:
        target = self.resolve_safe_path(path)
        if not target.is_file():
            raise ToolError(f"file not found: {path}")
        text = unicodedata.normalize("NFC", target.read_text(encoding="utf-8", errors="replace"))
        return {"path": path, "content": text, "bytes": target.stat().st_size}

    def write_file(self, path: str, content: str) -> dict[str, Any]:
        target = self.resolve_safe_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        normalized = unicodedata.normalize("NFC", content)
        target.write_text(normalized, encoding="utf-8")
        return {
            "path": path,
            "bytes": target.stat().st_size,
            "sha256": canonical_file_hash(target),
        }

    def parse_bangla_pdf(self, path: str) -> dict[str, Any]:
        target = self.resolve_safe_path(path)
        if not target.is_file():
            raise ToolError(f"PDF file not found: {path}")
        raw = target.read_bytes()
        decoded = raw.decode("utf-8", errors="replace")
        # Extract text lines from PDF Tj operators if present, else fall back to readable lines.
        tj_matches = re.findall(r"\(([^()]*)\)\s*Tj", decoded)
        if tj_matches:
            lines = [unicodedata.normalize("NFC", m.strip()) for m in tj_matches if m.strip()]
        else:
            lines = [
                unicodedata.normalize("NFC", ln.strip())
                for ln in decoded.splitlines()
                if ln.strip() and not ln.startswith(("%", "<<", ">>", "endobj", "stream", "endstream"))
            ]
        return {"path": path, "lines": lines, "text": "\n".join(lines), "line_count": len(lines)}

    def query_csv(
        self,
        path: str,
        where: dict[str, str] | None = None,
        sum_column: str | None = None,
    ) -> dict[str, Any]:
        target = self.resolve_safe_path(path)
        if not target.is_file():
            raise ToolError(f"CSV file not found: {path}")
        text = unicodedata.normalize("NFC", target.read_text(encoding="utf-8"))
        reader = csv.DictReader(io.StringIO(text))
        rows: list[dict[str, str]] = []
        filters = {k: unicodedata.normalize("NFC", str(v)) for k, v in (where or {}).items()}
        for row in reader:
            norm_row = {
                k: unicodedata.normalize("NFC", (v or "").strip()) for k, v in row.items() if k is not None
            }
            if all(norm_row.get(fk) == fv for fk, fv in filters.items()):
                rows.append(norm_row)
        total: float | None = None
        if sum_column:
            total = 0.0
            for r in rows:
                val = r.get(sum_column, "")
                with contextlib.suppress(ValueError):
                    total += float(val.replace(",", ""))
        return {"path": path, "row_count": len(rows), "rows": rows, "sum": total}

    def run_shell(self, command: str, timeout_sec: float = 5.0) -> dict[str, Any]:
        require_host_execution("C15 os-cli")
        ws = self._require_workspace()
        lowered = command.lower()
        for bad in _FORBIDDEN_SHELL_TOKENS:
            if bad in lowered:
                raise ToolError(f"forbidden shell pattern {bad!r} in command")
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(ws),
            "LC_ALL": "C.UTF-8",
            "LANG": "C.UTF-8",
        }
        proc = subprocess.run(
            ["/bin/sh", "-c", command],
            cwd=str(ws),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        entry = {
            "command": command,
            "returncode": proc.returncode,
            "stdout": unicodedata.normalize("NFC", proc.stdout),
            "stderr": unicodedata.normalize("NFC", proc.stderr),
        }
        self.command_log.append(entry)
        return entry

    def output_hashes(self, paths: list[str] | None = None) -> dict[str, str]:
        ws = self._require_workspace()
        if paths is None:
            files = sorted(p for p in ws.rglob("*") if p.is_file())
            return {
                str(p.relative_to(ws)).replace("\\", "/"): canonical_file_hash(p) for p in files
            }
        return {
            p: canonical_file_hash(self.resolve_safe_path(p))
            for p in sorted(paths)
            if self.resolve_safe_path(p).is_file()
        }

    def state_hash(
        self,
        backend_db: Any,
        output_paths: list[str] | None = None,
        user_device_state: dict[str, Any] | None = None,
    ) -> str:
        ws = self._require_workspace()
        resolved: dict[str, Path] = {}
        if output_paths:
            for rel in output_paths:
                resolved[rel] = self.resolve_safe_path(rel)
        else:
            for p in sorted(ws.rglob("*")):
                if p.is_file():
                    resolved[str(p.relative_to(ws)).replace("\\", "/")] = p
        return os_state_hash(backend_db, resolved, user_device_state)


class RunShellArgs(BaseModel):
    command: str


class PathArgs(BaseModel):
    path: str


class WriteFileArgs(BaseModel):
    path: str
    content: str


class QueryCsvArgs(BaseModel):
    path: str
    where: dict[str, str] | None = Field(default=None)
    sum_column: str | None = Field(default=None)


def make_os_tools(controller: OSEnvironmentController) -> dict[str, ToolSpec]:
    """Build ToolSpec wrappers bound to an ``OSEnvironmentController`` instance."""
    reg: dict[str, ToolSpec] = {}

    @tool(
        reg,
        name="run_shell",
        description="Execute a sandboxed shell command inside the trial OS workspace.",
        description_bn="ট্রায়াল ওএস ওয়ার্কস্পেসের ভেতরে স্যান্ডবক্সড শেল কমান্ড চালান।",
        mutating=True,
    )
    def _run_shell(db: dict[str, Any], args: RunShellArgs) -> dict[str, Any]:
        return controller.run_shell(args.command)

    @tool(
        reg,
        name="read_file",
        description="Read a UTF-8 file from the sandboxed OS workspace.",
        description_bn="স্যান্ডবক্সড ওএস ওয়ার্কস্পেস থেকে UTF-8 ফাইল পড়ুন।",
        mutating=False,
    )
    def _read_file(db: dict[str, Any], args: PathArgs) -> dict[str, Any]:
        return controller.read_file(args.path)

    @tool(
        reg,
        name="write_file",
        description="Write a UTF-8 file inside the sandboxed OS workspace.",
        description_bn="স্যান্ডবক্সড ওএস ওয়ার্কস্পেসের ভেতরে UTF-8 ফাইল লিখুন।",
        mutating=True,
    )
    def _write_file(db: dict[str, Any], args: WriteFileArgs) -> dict[str, Any]:
        return controller.write_file(args.path, args.content)

    @tool(
        reg,
        name="parse_bangla_pdf",
        description="Extract UTF-8 NFC Bangla and English text from a PDF circular in the workspace.",
        description_bn="ওয়ার্কস্পেসের পিডিএফ সার্কুলার থেকে UTF-8 NFC বাংলা ও ইংরেজি টেক্সট বের করুন।",
        mutating=False,
    )
    def _parse_bangla_pdf(db: dict[str, Any], args: PathArgs) -> dict[str, Any]:
        return controller.parse_bangla_pdf(args.path)

    @tool(
        reg,
        name="query_csv",
        description="Query and optionally sum a CSV merchant ledger in the workspace.",
        description_bn="ওয়ার্কস্পেসের CSV মার্চেন্ট লেজার কোয়েরি ও যোগফল হিসাব করুন।",
        mutating=False,
    )
    def _query_csv(db: dict[str, Any], args: QueryCsvArgs) -> dict[str, Any]:
        return controller.query_csv(args.path, where=args.where, sum_column=args.sum_column)

    return reg
