"""Leaderboard: collect verified run files and render an honest table.

A leaderboard entry exists only when there is a *result file* produced by a real
run — no hand-typed numbers.  ``banglatau leaderboard build`` scans
``results/*.json``, keeps files whose ``dry_run`` flag is false, and writes
``results/leaderboard.json``.  The Markdown table has an explicit empty state so
the repository can ship before the first paid run without pretending otherwise.

Each result file records ``agent_model``, ``user_model``, condition, domain,
trials and the full aggregate, so an entry can be re-derived from the artifact
by anyone who has it.
"""

from __future__ import annotations

import html
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from banglatau import __version__
from banglatau.paths import repo_root, results_dir
from banglatau.tasksets import _manifest_path, load_manifest, sha256_file

__all__ = [
    "LeaderboardEntry",
    "build_leaderboard",
    "collect_results",
    "load_leaderboard",
    "render_html",
    "render_markdown",
    "write_leaderboard",
    "write_site",
]

_REQUIRED_KEYS = {"run_id", "created_at", "domain", "condition", "agent_model", "aggregate"}


@dataclass
class LeaderboardEntry:
    model: str
    user_model: str
    condition: str
    domain: str
    pass_hat: dict[str, float]
    mean_reward: float
    fidelity: dict[str, Any]
    failures: dict[str, int]
    trials: int
    n_tasks: int
    run_id: str
    created_at: str
    cost_usd: float = 0.0
    taskset_version: str = "v1.0"
    notes: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def pass1(self) -> float:
        return float(self.pass_hat.get("pass^1", 0.0))

    def as_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "user_model": self.user_model,
            "condition": self.condition,
            "domain": self.domain,
            "pass_hat": self.pass_hat,
            "mean_reward": self.mean_reward,
            "fidelity": self.fidelity,
            "failures": self.failures,
            "trials": self.trials,
            "n_tasks": self.n_tasks,
            "run_id": self.run_id,
            "created_at": self.created_at,
            "cost_usd": self.cost_usd,
            "taskset_version": self.taskset_version,
            "notes": self.notes,
            **({"extra": self.extra} if self.extra else {}),
        }


def _entry_from_result(data: dict[str, Any]) -> LeaderboardEntry | None:
    if not set(data) >= _REQUIRED_KEYS:
        return None
    agg = data.get("aggregate") or {}
    if not isinstance(agg, dict):
        return None
    try:
        pass_hat = {str(k): float(v) for k, v in (agg.get("pass_hat") or {}).items()}
        return LeaderboardEntry(
            model=str(data["agent_model"]),
            user_model=str(data.get("user_model", "")),
            condition=str(data.get("condition_id") or data["condition"]),
            domain=str(data["domain"]),
            pass_hat=pass_hat,
            mean_reward=float(agg.get("mean_reward", 0.0)),
            fidelity=dict(agg.get("fidelity") or {}),
            failures=dict(agg.get("failures") or {}),
            trials=int(data.get("trials", 1)),
            n_tasks=int(agg.get("n_tasks", 0)),
            run_id=str(data["run_id"]),
            created_at=str(data["created_at"]),
            cost_usd=float(data.get("cost_usd", 0.0)),
            taskset_version=str(data.get("taskset_version", "v1.0")),
        )
    except (TypeError, ValueError, AttributeError):
        # One malformed artifact must not break the whole leaderboard build.
        return None


def _validate_provenance(data: dict[str, Any]) -> str | None:
    if data.get("simulator_noncompliant"):
        return "simulator_noncompliant"
    if int(data.get("infra_errors", data.get("infra_error_count", 0)) or 0) > 0:
        return "unresolved infra_errors"
    ver = data.get("taskset_version")
    if not ver:
        return "missing taskset_version"
    mpath = _manifest_path(str(ver))
    if not mpath.exists():
        return f"unknown taskset_version {ver!r}"
    manifest = load_manifest(str(ver), manifest_file=mpath)
    expected_msha = sha256_file(mpath)
    if data.get("manifest_sha256") != expected_msha:
        return "manifest_sha256 mismatch"
    if data.get("condition_fingerprint_sha256") != manifest.get("condition_fingerprint_sha256"):
        return "condition_fingerprint_sha256 mismatch"
    return None


def collect_results(
    directory: Path | None = None,
    *,
    rejected: list[dict[str, str]] | None = None,
    validate_provenance: bool = False,
) -> list[LeaderboardEntry]:
    """Scan ``results/*.json`` for real (non-dry-run) run files."""
    base = directory or results_dir()
    if not base.exists():
        return []
    entries: list[LeaderboardEntry] = []
    for path in sorted(base.glob("*.json")):
        if path.name in {"leaderboard.json", "compare.json"}:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(data, dict) or data.get("dry_run"):
            continue
        if data.get("simulator_noncompliant"):
            if rejected is not None:
                rejected.append({"file": path.name, "reason": "simulator_noncompliant"})
            continue
        if validate_provenance:
            reason = _validate_provenance(data)
            if reason is not None:
                if rejected is not None:
                    rejected.append({"file": path.name, "reason": reason})
                continue
        entry = _entry_from_result(data)
        if entry is not None:
            entry.extra["result_file"] = path.name
            entries.append(entry)
    return entries


def build_leaderboard(directory: Path | None = None) -> list[dict[str, Any]]:
    """Build and persist ``results/leaderboard.json``; returns the entries."""
    base = directory or results_dir()
    rejected: list[dict[str, str]] = []
    entries = collect_results(base, rejected=rejected, validate_provenance=True)
    entries.sort(key=lambda e: (e.taskset_version, e.condition, e.domain, -e.pass1, e.model))
    entry_dicts = [e.as_dict() for e in entries]
    by_version: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ed in entry_dicts:
        by_version[ed["taskset_version"]].append(ed)
    payload = {
        "schema_version": 1,
        "generated_from": "results/*.json (dry_run=false only)",
        "entries": entry_dicts,
        "by_version": dict(by_version),
        "rejected": rejected,
    }
    base.mkdir(parents=True, exist_ok=True)
    (base / "leaderboard.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return entry_dicts


def load_leaderboard(directory: Path | None = None) -> list[dict[str, Any]]:
    base = directory or results_dir()
    path = base / "leaderboard.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("entries") or [])


_EMPTY_STATE = (
    "> **No verified results yet.** The leaderboard is populated by real run\n"
    "> files in `results/`; nothing here is hand-typed. Run `banglatau run`\n"
    "> with a model you have access to, then `banglatau leaderboard build`.\n"
)


def render_markdown(entries: list[dict[str, Any]] | None = None) -> str:
    """Render the leaderboard as Markdown, with an explicit empty state."""
    rows = entries if entries is not None else load_leaderboard()
    header = (
        "# BanglaTau leaderboard\n\n"
        "Scores are `pass^k` (unbiased, τ-bench definition) on the full task set of\n"
        "each domain. Every row is generated from a result file in [`results/`](../results/);\n"
        "dry runs and mock agents are excluded. See [docs/leaderboard.md](../docs/leaderboard.md)\n"
        "for the submission process.\n\n"
    )
    if not rows:
        return header + _EMPTY_STATE
    c0_by_key: dict[tuple[str, str, str], float] = {}
    for row in rows:
        if row.get("condition") == "C0":
            c0_by_key[
                (str(row.get("model")), str(row.get("user_model")), str(row.get("domain")))
            ] = float((row.get("pass_hat") or {}).get("pass^1", 0.0))
    lines = [
        header,
        "| Model | User sim | Cond | Domain | pass^1 | Δ vs C0 | pass^2 | pass^3 | Lang fidelity | Tasks | Date |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        ph = row.get("pass_hat") or {}
        fid = row.get("fidelity") or {}
        fidelity = fid.get("script_match")
        p1_val = ph.get("pass^1")
        c0_val = c0_by_key.get(
            (str(row.get("model")), str(row.get("user_model")), str(row.get("domain")))
        )
        delta_str = (
            f"{float(p1_val) - c0_val:+.3f}"
            if p1_val is not None and c0_val is not None and row.get("condition") != "C0"
            else "—"
        )
        lines.append(
            "| {model} | {user} | {cond} | {domain} | {p1} | {delta} | {p2} | {p3} | {fid} | {n} | {date} |".format(
                model=row.get("model", "?"),
                user=row.get("user_model", "?"),
                cond=row.get("condition", "?"),
                domain=row.get("domain", "?"),
                p1=_fmt(p1_val),
                delta=delta_str,
                p2=_fmt(ph.get("pass^2")),
                p3=_fmt(ph.get("pass^3")),
                fid=_fmt(fidelity),
                n=row.get("n_tasks", "?"),
                date=str(row.get("created_at", ""))[:10],
            )
        )
    lines.append(
        "\n_Generated by `banglatau leaderboard build`. Rows are sorted by condition, "
        "domain and pass^1. Cost and failure breakdowns live in each result file._\n"
    )
    return "\n".join(lines)


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):.3f}"
    except (TypeError, ValueError):
        return str(value)


def write_leaderboard(directory: Path | None = None) -> Path:
    """Write ``results/LEADERBOARD.md`` from the current leaderboard."""
    base = directory or results_dir()
    path = base / "LEADERBOARD.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(load_leaderboard(base)), encoding="utf-8")
    return path


def render_html(
    entries: list[dict[str, Any]] | None = None,
    *,
    generated_at: str | None = None,
) -> str:
    """Render the self-contained static HTML leaderboard for GitHub Pages."""
    rows = entries if entries is not None else load_leaderboard()
    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    c0_by_key: dict[tuple[str, str, str], float] = {}
    for row in rows:
        if row.get("condition") == "C0":
            c0_by_key[
                (str(row.get("model")), str(row.get("user_model")), str(row.get("domain")))
            ] = float((row.get("pass_hat") or {}).get("pass^1", 0.0))

    table_rows_html: list[str] = []
    for row in rows:
        ph = row.get("pass_hat") or {}
        fid = row.get("fidelity") or {}
        p1_val = ph.get("pass^1")
        c0_val = c0_by_key.get(
            (str(row.get("model")), str(row.get("user_model")), str(row.get("domain")))
        )
        delta_str = (
            f"{float(p1_val) - c0_val:+.3f}"
            if p1_val is not None and c0_val is not None and row.get("condition") != "C0"
            else "—"
        )
        cost_str = f"${float(row.get('cost_usd', 0.0)):.2f}"
        table_rows_html.append(
            "<tr>"
            f"<td><code>{html.escape(str(row.get('model', '?')))}</code></td>"
            f"<td><code>{html.escape(str(row.get('user_model', '?')))}</code></td>"
            f"<td>{html.escape(str(row.get('condition', '?')))}</td>"
            f"<td>{html.escape(str(row.get('domain', '?')))}</td>"
            f"<td>{html.escape(_fmt(p1_val))}</td>"
            f"<td>{html.escape(delta_str)}</td>"
            f"<td>{html.escape(_fmt(ph.get('pass^2')))}</td>"
            f"<td>{html.escape(_fmt(ph.get('pass^3')))}</td>"
            f"<td>{html.escape(_fmt(fid.get('script_match')))}</td>"
            f"<td>{html.escape(str(row.get('n_tasks', '?')))}</td>"
            f"<td>{html.escape(cost_str)}</td>"
            f"<td>{html.escape(str(row.get('created_at', ''))[:10])}</td>"
            "</tr>"
        )

    if table_rows_html:
        body_section = (
            "<div class='controls'>"
            "<input id='filter' type='search' placeholder='Filter model, condition (C0–C3), or domain…' aria-label='Filter leaderboard rows'>"
            "</div>"
            "<div class='table-wrap'><table id='lb-table'>"
            "<thead><tr>"
            "<th>Model</th><th>User Sim</th><th>Cond</th><th>Domain</th>"
            "<th>pass^1</th><th>Δ vs C0</th><th>pass^2</th><th>pass^3</th>"
            "<th>Script Match</th><th>Tasks</th><th>Cost</th><th>Date</th>"
            "</tr></thead>"
            f"<tbody>{''.join(table_rows_html)}</tbody>"
            "</table></div>"
            "<script>"
            "const f=document.getElementById('filter');"
            "f&&f.addEventListener('input',()=>{"
            "const q=f.value.toLowerCase().trim();"
            "for(const r of document.querySelectorAll('#lb-table tbody tr')){"
            "r.style.display=r.textContent.toLowerCase().includes(q)?'':'none';"
            "}});"
            "</script>"
        )
    else:
        body_section = (
            "<section class='empty-state'>"
            "<h2>No verified results yet / এখনও কোনো যাচাইকৃত ফলাফল নেই</h2>"
            "<p>Every leaderboard row is generated strictly from verified, non-dry-run files in "
            "<code>results/*.json</code>. Mock runs and files with mismatched taskset hashes are excluded.</p>"
            "<pre><code>uv run python scripts/run_baseline_matrix.py --agent ollama/qwen2.5:7b --dry-run\n"
            "uv run banglatau leaderboard build</code></pre>"
            "</section>"
        )

    return (
        "<!doctype html>\n"
        "<html lang='en'>\n<head>\n"
        "<meta charset='utf-8'>\n"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>\n"
        "<title>BanglaTau Leaderboard</title>\n"
        "<style>"
        "body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:1120px;margin:0 auto;padding:2rem 1.25rem;color:#0f172a;background:#f8fafc;line-height:1.5}"
        "header{margin-bottom:1.5rem;border-bottom:1px solid #e2e8f0;padding-bottom:1rem}"
        "h1{margin:0 0 .35rem;font-size:1.75rem}"
        ".meta{color:#475569;font-size:.92rem}"
        ".badges{display:flex;gap:.5rem;flex-wrap:wrap;margin:.75rem 0}"
        ".badge{background:#e2e8f0;color:#1e293b;padding:.2rem .6rem;border-radius:999px;font-size:.8rem;font-weight:600}"
        ".empty-state{background:#fff;border:1px solid #cbd5e1;border-left:4px solid #0f766e;border-radius:.5rem;padding:1.25rem 1.5rem}"
        ".controls{margin:1rem 0}"
        "input[type=search]{width:100%;max-width:420px;padding:.55rem .75rem;border:1px solid #cbd5e1;border-radius:.4rem;font-size:.95rem}"
        ".table-wrap{overflow-x:auto;background:#fff;border:1px solid #e2e8f0;border-radius:.5rem}"
        "table{width:100%;border-collapse:collapse;font-size:.9rem}"
        "th,td{text-align:left;padding:.65rem .75rem;border-bottom:1px solid #e2e8f0;white-space:nowrap}"
        "th{background:#f1f5f9;font-weight:600}"
        "pre{background:#0f172a;color:#e2e8f0;padding:.85rem 1rem;border-radius:.4rem;overflow-x:auto;font-size:.85rem}"
        "footer{margin-top:2rem;color:#64748b;font-size:.85rem}"
        "a{color:#0f766e}"
        "</style>\n</head>\n<body>\n"
        "<header>"
        "<h1>BanglaTau Leaderboard</h1>"
        "<div class='meta'>Executable Tool-Agent-User benchmark for Bangla &amp; Banglish customer-service agents (taskset <code>v1.0</code>, 192 scenarios × C0–C3).</div>"
        "<div class='badges'>"
        "<span class='badge'>192 Tasks</span>"
        "<span class='badge'>4 Domains (MFS, F-Commerce, Bank, Telecom)</span>"
        "<span class='badge'>Conditions C0–C3</span>"
        f"<span class='badge'>Package v{html.escape(__version__)}</span>"
        "</div>"
        "</header>\n"
        f"{body_section}\n"
        "<footer>"
        f"Generated from <code>results/*.json</code> on {html.escape(stamp)} · "
        "<a href='./leaderboard.json'>Raw JSON</a> · "
        "<a href='https://github.com/nurunnobejisan/BanglaTau'>GitHub Repository</a>"
        "</footer>\n"
        "</body>\n</html>\n"
    )


def write_site(
    directory: Path | None = None,
    site_dir: Path | None = None,
) -> Path:
    """Build static leaderboard site under ``leaderboard/site/``."""
    base = directory or results_dir()
    out_dir = site_dir or (repo_root() / "leaderboard" / "site")
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = load_leaderboard(base)
    lb_json = base / "leaderboard.json"
    if lb_json.exists():
        (out_dir / "leaderboard.json").write_text(
            lb_json.read_text(encoding="utf-8"), encoding="utf-8"
        )
    else:
        (out_dir / "leaderboard.json").write_text(
            json.dumps({"schema_version": 1, "entries": entries}, indent=2), encoding="utf-8"
        )
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    index_path = out_dir / "index.html"
    index_path.write_text(render_html(entries), encoding="utf-8")
    return index_path
