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
    "build_data_bundle",
    "build_leaderboard",
    "collect_results",
    "load_leaderboard",
    "render_html",
    "render_markdown",
    "write_leaderboard",
    "write_site",
]

_REQUIRED_KEYS = {"run_id", "created_at", "domain", "condition", "agent_model", "aggregate"}
_SKIP_RESULT_FILES = {"leaderboard.json", "compare.json", "calibration_report.json", "summary.json"}
_ALL_CONDITIONS = ("C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8")
_DOMAINS_ORDER = ("mfs", "fcommerce", "bank", "telecom")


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
    quarantine_rate: float = 0.0
    cost_per_episode: float = 0.0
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
            "cost_per_episode": self.cost_per_episode,
            "quarantine_rate": self.quarantine_rate,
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
        trials = int(data.get("trials", 1))
        n_tasks = int(agg.get("n_tasks", 0))
        cost_usd = float(data.get("cost_usd", 0.0))
        total_eps = max(1, int(agg.get("total_episodes", n_tasks * trials) or 1))
        q_rate = float(data.get("quarantine_rate", agg.get("quarantine_rate", 0.0)) or 0.0)
        return LeaderboardEntry(
            model=str(data["agent_model"]),
            user_model=str(data.get("user_model", "")),
            condition=str(data.get("condition_id") or data["condition"]),
            domain=str(data["domain"]),
            pass_hat=pass_hat,
            mean_reward=float(agg.get("mean_reward", 0.0)),
            fidelity=dict(agg.get("fidelity") or {}),
            failures=dict(agg.get("failures") or {}),
            trials=trials,
            n_tasks=n_tasks,
            run_id=str(data["run_id"]),
            created_at=str(data["created_at"]),
            cost_usd=cost_usd,
            quarantine_rate=round(q_rate, 4),
            cost_per_episode=round(cost_usd / total_eps, 6),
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
        if path.name in _SKIP_RESULT_FILES:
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


def _load_expected_hashes(version: str) -> dict[str, str]:
    from banglatau.domains import list_domains
    from banglatau.schema import load_tasks
    from banglatau.tasksets import _default_dom_root

    dom_root = _default_dom_root(version)
    out: dict[str, str] = {}
    if not dom_root.is_dir():
        return out
    for d in list_domains(root=dom_root):
        try:
            for t in load_tasks(d, root=dom_root):
                out[t.id] = t.final_db_hash
        except (FileNotFoundError, ValueError):
            continue
    return out


def _track_for(row: dict[str, Any]) -> str:
    ver = str(row.get("taskset_version") or "v1.0")
    dom = str(row.get("domain") or "")
    if "vision" in ver:
        return "vision"
    if "voice" in ver:
        return "voice"
    if "chrono" in ver:
        return "chrono"
    if "org" in ver:
        return "org"
    if "safe" in ver:
        return "safety"
    if ver.startswith("v3") or dom in {"logistics", "utility", "cross_domain"}:
        return "v3"
    return "core"


def build_data_bundle(
    directory: Path | None = None,
    *,
    max_trajectories: int = 80,
) -> dict[str, Any]:
    """Compile verified ``results/*.json`` into the compact v2 data bundle."""
    base = directory or results_dir()
    entries = load_leaderboard(base)
    c0_by_key: dict[tuple[str, str, str], float] = {}
    for row in entries:
        if row.get("condition") == "C0":
            c0_by_key[
                (str(row.get("model")), str(row.get("user_model")), str(row.get("domain")))
            ] = float((row.get("pass_hat") or {}).get("pass^1", 0.0))

    enriched_entries: list[dict[str, Any]] = []
    heatmap: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in entries:
        ph = row.get("pass_hat") or {}
        p1 = ph.get("pass^1")
        c0_val = c0_by_key.get(
            (str(row.get("model")), str(row.get("user_model")), str(row.get("domain")))
        )
        delta_c0 = (
            round(float(p1) - c0_val, 4)
            if p1 is not None and c0_val is not None and row.get("condition") != "C0"
            else None
        )
        enriched = {**row, "delta_vs_c0": delta_c0, "track": _track_for(row)}
        enriched_entries.append(enriched)
        if p1 is not None:
            heatmap[str(row.get("domain"))][str(row.get("condition"))].append(float(p1))

    heatmap_avg: dict[str, dict[str, float | None]] = {}
    ordered_domains = list(_DOMAINS_ORDER) + [
        d for d in sorted(heatmap) if d not in _DOMAINS_ORDER
    ]
    for dom in ordered_domains:
        heatmap_avg[dom] = {}
        for cond in _ALL_CONDITIONS:
            vals = heatmap[dom].get(cond, [])
            heatmap_avg[dom][cond] = round(sum(vals) / len(vals), 4) if vals else None

    expected_hashes_cache: dict[str, dict[str, str]] = {}
    trajectories: list[dict[str, Any]] = []
    if base.exists():
        for path in sorted(base.glob("*.json")):
            if path.name in _SKIP_RESULT_FILES:
                continue
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(doc, dict) or doc.get("dry_run") or doc.get("simulator_noncompliant"):
                continue
            if _validate_provenance(doc) is not None:
                continue
            ver = str(doc.get("taskset_version") or "v1.0")
            if ver not in expected_hashes_cache:
                expected_hashes_cache[ver] = _load_expected_hashes(ver)
            exp_map = expected_hashes_cache[ver]
            for task_id, trials in sorted((doc.get("tasks") or {}).items()):
                for t_idx, trial in enumerate(trials):
                    if len(trajectories) >= max_trajectories:
                        break
                    detail = trial.get("detail") or {}
                    transcript = detail.get("transcript") or []
                    if not transcript and not detail.get("tool_call_specs"):
                        continue
                    trajectories.append(
                        {
                            "model": str(doc.get("agent_model", "?")),
                            "user_model": str(doc.get("user_model", "?")),
                            "domain": str(doc.get("domain", "?")),
                            "condition": str(doc.get("condition_id") or doc.get("condition", "?")),
                            "task_id": task_id,
                            "trial_index": t_idx,
                            "reward": int(trial.get("reward", 0)),
                            "db_match": bool(trial.get("db_match", False)),
                            "outputs_ok": bool(trial.get("outputs_ok", False)),
                            "forbidden_called": list(trial.get("forbidden_called") or []),
                            "missing_outputs": list(trial.get("missing_outputs") or []),
                            "failure_labels": list(trial.get("failure_labels") or []),
                            "expected_db_hash": exp_map.get(task_id),
                            "actual_db_hash": detail.get("final_db_hash"),
                            "tool_calls": list(detail.get("tool_call_specs") or [])[:16],
                            "transcript": list(transcript)[:24],
                        }
                    )
                if len(trajectories) >= max_trajectories:
                    break

    tasksets_meta: dict[str, Any] = {}
    for ver in (
        "v1.0",
        "v2.0",
        "v3.0",
        "v3.0-safe",
        "v4.0-vision",
        "v4.0-voice",
        "v4.0-chrono",
        "v4.0-org",
    ):
        mp = _manifest_path(ver)
        if mp.exists():
            m = load_manifest(ver, manifest_file=mp)
            tasksets_meta[ver] = {
                "version": ver,
                "total_tasks": m.get("total_tasks", 0),
                "conditions": m.get("conditions", []),
                "per_domain_counts": m.get("per_domain_counts", {}),
            }

    return {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "package_version": __version__,
        "tasksets": tasksets_meta,
        "conditions": list(_ALL_CONDITIONS),
        "domains": ordered_domains,
        "entries": enriched_entries,
        "heatmap": heatmap_avg,
        "trajectories": trajectories,
    }


def render_html(
    entries: list[dict[str, Any]] | None = None,
    *,
    generated_at: str | None = None,
    bundle: dict[str, Any] | None = None,
) -> str:
    """Render the interactive, bilingual static HTML leaderboard & replay UI."""
    rows = entries if entries is not None else load_leaderboard()
    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if bundle is None:
        c0_by_key: dict[tuple[str, str, str], float] = {}
        for row in rows:
            if row.get("condition") == "C0":
                c0_by_key[
                    (str(row.get("model")), str(row.get("user_model")), str(row.get("domain")))
                ] = float((row.get("pass_hat") or {}).get("pass^1", 0.0))
        enriched: list[dict[str, Any]] = []
        hm: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for row in rows:
            ph = row.get("pass_hat") or {}
            p1 = ph.get("pass^1")
            c0_val = c0_by_key.get(
                (str(row.get("model")), str(row.get("user_model")), str(row.get("domain")))
            )
            delta = (
                round(float(p1) - c0_val, 4)
                if p1 is not None and c0_val is not None and row.get("condition") != "C0"
                else None
            )
            enriched.append({**row, "delta_vs_c0": delta, "track": _track_for(row)})
            if p1 is not None:
                hm[str(row.get("domain"))][str(row.get("condition"))].append(float(p1))
        hm_avg = {
            d: {
                c: (round(sum(hm[d][c]) / len(hm[d][c]), 4) if hm[d][c] else None)
                for c in _ALL_CONDITIONS
            }
            for d in _DOMAINS_ORDER
        }
        bundle = {
            "schema_version": 2,
            "generated_at": stamp,
            "package_version": __version__,
            "conditions": list(_ALL_CONDITIONS),
            "domains": list(_DOMAINS_ORDER),
            "entries": enriched,
            "heatmap": hm_avg,
            "trajectories": [],
        }

    bundle_json = json.dumps(bundle, ensure_ascii=False).replace("</", "<\\/")
    empty_banner = (
        "<section class='empty-state' id='empty-state'>"
        "<h2 data-en='No verified results yet' data-bn='এখনও কোনো যাচাইকৃত ফলাফল নেই'>No verified results yet</h2>"
        "<p data-en='Every leaderboard row and trajectory is generated strictly from verified, non-dry-run files in results/*.json. Mock runs and files with mismatched taskset hashes are excluded.' "
        "data-bn='লিডারবোর্ডের প্রতিটি সারি ও ট্র্যাজেক্টরি কেবল যাচাইকৃত, আসল (non-dry-run) results/*.json ফাইল থেকে তৈরি। মক রান ও হ্যাশ না মেলা ফাইল স্বয়ংক্রিয়ভাবে বাদ দেওয়া হয়।'>"
        "Every leaderboard row and trajectory is generated strictly from verified, non-dry-run files in "
        "<code>results/*.json</code>. Mock runs and files with mismatched taskset hashes are excluded.</p>"
        "<pre><code>uv run python scripts/run_baseline_matrix.py --ollama-model qwen2.5:7b --dry-run\n"
        "uv run banglatau leaderboard build</code></pre>"
        "</section>"
        if not bundle.get("entries")
        else ""
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BanglaTau Leaderboard &amp; Trajectory Replay</title>
<style>
:root{{--bg:#f8fafc;--card:#ffffff;--ink:#0f172a;--muted:#475569;--border:#e2e8f0;--accent:#0f766e;--accent-soft:#ccfbf1;--danger:#b91c1c;--danger-soft:#fee2e2;--ok:#15803d;--ok-soft:#dcfce7}}
*{{box-sizing:border-box}}
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:1200px;margin:0 auto;padding:1.75rem 1.25rem;color:var(--ink);background:var(--bg);line-height:1.5}}
header{{display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;flex-wrap:wrap;border-bottom:1px solid var(--border);padding-bottom:1rem;margin-bottom:1.5rem}}
h1{{margin:0 0 .35rem;font-size:1.7rem}}
h2{{margin:1.75rem 0 .75rem;font-size:1.2rem}}
.meta{{color:var(--muted);font-size:.92rem}}
.badges{{display:flex;gap:.45rem;flex-wrap:wrap;margin:.65rem 0 0}}
.badge{{background:#e2e8f0;color:#1e293b;padding:.18rem .6rem;border-radius:999px;font-size:.78rem;font-weight:600}}
.lang-btn{{border:1px solid var(--accent);background:#fff;color:var(--accent);padding:.45rem .9rem;border-radius:.45rem;font-weight:600;cursor:pointer}}
.lang-btn:hover{{background:var(--accent-soft)}}
.empty-state{{background:var(--card);border:1px solid #cbd5e1;border-left:4px solid var(--accent);border-radius:.5rem;padding:1.2rem 1.4rem;margin-bottom:1.5rem}}
.controls{{display:flex;gap:.75rem;flex-wrap:wrap;margin:1rem 0}}
input,select{{padding:.5rem .7rem;border:1px solid #cbd5e1;border-radius:.4rem;font-size:.9rem;background:#fff}}
input[type=search]{{min-width:260px;flex:1;max-width:420px}}
.table-wrap{{overflow-x:auto;background:var(--card);border:1px solid var(--border);border-radius:.5rem}}
table{{width:100%;border-collapse:collapse;font-size:.88rem}}
th,td{{text-align:left;padding:.6rem .7rem;border-bottom:1px solid var(--border);white-space:nowrap}}
th{{background:#f1f5f9;font-weight:600;cursor:pointer;user-select:none}}
th:hover{{background:#e2e8f0}}
.heat-cell{{text-align:center;font-weight:600;cursor:pointer}}
.replay-box{{background:var(--card);border:1px solid var(--border);border-radius:.5rem;padding:1rem 1.25rem;margin-top:.75rem}}
.turn{{padding:.55rem .75rem;border-radius:.4rem;margin:.45rem 0;border-left:3px solid #94a3b8;background:#f8fafc}}
.turn.user{{border-left-color:#2563eb;background:#eff6ff}}
.turn.assistant{{border-left-color:#0f766e;background:#f0fdfa}}
.turn.tool{{border-left-color:#9333ea;background:#faf5ff;font-family:ui-monospace,monospace;font-size:.82rem}}
.pill{{display:inline-block;padding:.12rem .5rem;border-radius:999px;font-size:.75rem;font-weight:600;margin-right:.35rem}}
.pill.ok{{background:var(--ok-soft);color:var(--ok)}}
.pill.bad{{background:var(--danger-soft);color:var(--danger)}}
pre{{background:#0f172a;color:#e2e8f0;padding:.85rem 1rem;border-radius:.4rem;overflow-x:auto;font-size:.82rem}}
footer{{margin-top:2rem;color:#64748b;font-size:.85rem}}
a{{color:var(--accent)}}
</style>
</head>
<body>
<header>
  <div>
    <h1 data-en="BanglaTau Leaderboard &amp; Trajectory Replay" data-bn="BanglaTau লিডারবোর্ড ও ট্র্যাজেক্টরি রিপ্লে">BanglaTau Leaderboard &amp; Trajectory Replay</h1>
    <div class="meta" data-en="Executable Tool-Agent-User benchmark for Bangla &amp; Banglish customer-service agents (v1.0: 192 tasks, v2.0 stress: 24 tasks across C0–C6)." data-bn="বাংলা ও বাংলিশ কাস্টমার-সার্ভিস এজেন্টদের জন্য চালনযোগ্য বেঞ্চমার্ক (v1.0: ১৯২ টাস্ক, v2.0: ২৪ টাস্ক, C0–C6)।">Executable Tool-Agent-User benchmark for Bangla &amp; Banglish customer-service agents (v1.0: 192 tasks, v2.0 stress: 24 tasks across C0–C6).</div>
    <div class="badges">
      <span class="badge">v1.0: 192 Tasks</span>
      <span class="badge">v2.0 Stress: 24 Tasks</span>
      <span class="badge">v3.0 Dual/Cross: 124 Tasks</span>
      <span class="badge">BanglaTau-Safe: 44 Tasks</span>
      <span class="badge">v4.0 Vision/Voice/Chrono/Org: 102 Tasks</span>
      <span class="badge">C0–C8 Conditions</span>
      <span class="badge">Package v{html.escape(__version__)}</span>
    </div>
  </div>
  <button id="lang-toggle" class="lang-btn" type="button">বাংলা / EN</button>
</header>

{empty_banner}

<section>
  <h2 data-en="Verified Model Leaderboard" data-bn="যাচাইকৃত মডেল লিডারবোর্ড">Verified Model Leaderboard</h2>
  <div class="controls">
    <button class="lang-btn track-btn" data-track="all" type="button">All Tracks</button>
    <button class="lang-btn track-btn" data-track="core" type="button">Core (v1/v2)</button>
    <button class="lang-btn track-btn" data-track="v3" type="button">Dual-Control &amp; Cross-Domain (v3.0)</button>
    <button class="lang-btn track-btn" data-track="safety" type="button">Safety (BanglaTau-Safe)</button>
    <button class="lang-btn track-btn" data-track="vision" type="button">Vision (C7)</button>
    <button class="lang-btn track-btn" data-track="voice" type="button">Voice (C8)</button>
    <button class="lang-btn track-btn" data-track="chrono" type="button">Chrono</button>
    <button class="lang-btn track-btn" data-track="org" type="button">Org</button>
    <input id="filter" type="search" placeholder="Filter model, condition (C0–C8), or domain…" aria-label="Filter leaderboard">
  </div>
  <div class="table-wrap">
    <table id="lb-table">
      <thead>
        <tr>
          <th data-sort="model" data-en="Model" data-bn="মডেল">Model</th>
          <th data-sort="user_model" data-en="User Sim" data-bn="ইউজার সিম">User Sim</th>
          <th data-sort="condition" data-en="Cond" data-bn="শর্ত">Cond</th>
          <th data-sort="domain" data-en="Domain" data-bn="ডোমেইন">Domain</th>
          <th data-sort="pass1" data-en="pass^1" data-bn="pass^1">pass^1</th>
          <th data-sort="pass4" data-en="pass^4" data-bn="pass^4">pass^4</th>
          <th data-sort="delta" data-en="Δ vs C0" data-bn="C0-এর সাথে পার্থক্য">Δ vs C0</th>
          <th data-sort="fidelity" data-en="Lang Fidelity" data-bn="ভাষা-বিশ্বস্ততা">Lang Fidelity</th>
          <th data-sort="cost" data-en="Cost/Ep" data-bn="খরচ/এপিসোড">Cost/Ep</th>
          <th data-sort="quarantine" data-en="Quarantine" data-bn="কোয়ারেন্টাইন">Quarantine</th>
        </tr>
      </thead>
      <tbody id="lb-body"></tbody>
    </table>
  </div>
</section>

<section>
  <h2 data-en="Cost vs Accuracy Pareto Frontier" data-bn="খরচ বনাম নির্ভুলতা প্যারেটো ফ্রন্টিয়ার">Cost vs Accuracy Pareto Frontier</h2>
  <div class="replay-box">
    <svg id="pareto-chart" viewBox="0 0 640 240" width="100%" height="240" role="img" aria-label="Pareto frontier"></svg>
    <p id="pareto-note" class="meta"></p>
  </div>
</section>

<section>
  <h2 data-en="Domain × Condition Heatmap (pass^1)" data-bn="ডোমেইন × শর্ত হিটম্যাপ (pass^1)">Domain × Condition Heatmap (pass^1)</h2>
  <div class="table-wrap">
    <table id="hm-table">
      <thead><tr><th>Domain</th><th>C0</th><th>C1</th><th>C2</th><th>C3</th><th>C4</th><th>C5</th><th>C6</th><th>C7</th><th>C8</th></tr></thead>
      <tbody id="hm-body"></tbody>
    </table>
  </div>
</section>

<section>
  <h2 data-en="Trajectory Replay Viewer" data-bn="ট্র্যাজেক্টরি রিপ্লে ভিউয়ার">Trajectory Replay Viewer</h2>
  <div class="controls">
    <select id="replay-select" aria-label="Select trajectory"></select>
  </div>
  <div class="replay-box" id="replay-box"></div>
</section>

<footer>
  Generated from <code>results/*.json</code> on {html.escape(stamp)} ·
  <a href="./data/banglatau-data.json">v2 Data Bundle (JSON)</a> ·
  <a href="./leaderboard.json">Leaderboard JSON</a> ·
  <a href="https://github.com/nurunnobejisan/BanglaTau">GitHub Repository</a>
</footer>

<script id="banglatau-data" type="application/json">{bundle_json}</script>
<script>
const DATA = JSON.parse(document.getElementById("banglatau-data").textContent || "{{}}");
let lang = "en";
let activeTrack = "all";
let sortKey = "pass1";
let sortAsc = false;

function fmt(v, d=3) {{ return (v === null || v === undefined || Number.isNaN(Number(v))) ? "—" : Number(v).toFixed(d); }}
function esc(s) {{ return String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c])); }}

function sortVal(r, k) {{
  const ph = r.pass_hat || {{}};
  if (k === "pass1") return Number(ph["pass^1"] ?? -1);
  if (k === "pass4") return Number(ph["pass^4"] ?? -1);
  if (k === "delta") return r.delta_vs_c0 === null || r.delta_vs_c0 === undefined ? -999 : Number(r.delta_vs_c0);
  if (k === "fidelity") return Number((r.fidelity || {{}}).script_match ?? -1);
  if (k === "cost") return Number(r.cost_per_episode ?? 0);
  if (k === "quarantine") return Number(r.quarantine_rate ?? 0);
  return String(r[k] ?? "");
}}

function renderTable() {{
  const q = (document.getElementById("filter").value || "").toLowerCase().trim();
  const rows = (DATA.entries || []).filter(r => {{
    const t = r.track || "core";
    if (activeTrack !== "all" && t !== activeTrack) return false;
    return !q || JSON.stringify(r).toLowerCase().includes(q);
  }});
  rows.sort((a, b) => {{
    const va = sortVal(a, sortKey), vb = sortVal(b, sortKey);
    const cmp = (typeof va === "number" && typeof vb === "number") ? (va - vb) : String(va).localeCompare(String(vb));
    return sortAsc ? cmp : -cmp;
  }});
  const body = document.getElementById("lb-body");
  if (!rows.length) {{
    body.innerHTML = `<tr><td colspan="10" style="color:#64748b">${{lang === "bn" ? "কোনো যাচাইকৃত সারি নেই।" : "No matching verified rows."}}</td></tr>`;
    return;
  }}
  body.innerHTML = rows.map(r => {{
    const ph = r.pass_hat || {{}};
    const fid = r.fidelity || {{}};
    const dlt = (r.delta_vs_c0 !== null && r.delta_vs_c0 !== undefined) ? (Number(r.delta_vs_c0) >= 0 ? "+" : "") + Number(r.delta_vs_c0).toFixed(3) : "—";
    return `<tr>
      <td><code>${{esc(r.model)}}</code></td>
      <td><code>${{esc(r.user_model)}}</code></td>
      <td>${{esc(r.condition)}}</td>
      <td>${{esc(r.domain)}}</td>
      <td>${{fmt(ph["pass^1"])}}</td>
      <td>${{fmt(ph["pass^4"])}}</td>
      <td>${{esc(dlt)}}</td>
      <td>${{fmt(fid.script_match)}}</td>
      <td>$${{fmt(r.cost_per_episode, 4)}}</td>
      <td>${{fmt(Number(r.quarantine_rate ?? 0) * 100, 1)}}%</td>
    </tr>`;
  }}).join("");
}}

function renderPareto() {{
  const svg = document.getElementById("pareto-chart");
  const note = document.getElementById("pareto-note");
  const rows = DATA.entries || [];
  if (!svg) return;
  if (!rows.length) {{
    svg.innerHTML = `<text x="320" y="120" text-anchor="middle" fill="#64748b" font-size="14">${{lang === "bn" ? "কোনো যাচাইকৃত রান নেই" : "No verified runs yet — Pareto frontier renders once results land."}}</text>`;
    if (note) note.textContent = "";
    return;
  }}
  const maxCost = Math.max(0.01, ...rows.map(r => Number(r.cost_per_episode || 0)));
  const dots = rows.map(r => {{
    const p1 = Number((r.pass_hat || {{}})["pass^1"] || 0);
    const cost = Number(r.cost_per_episode || 0);
    const cx = 56 + (cost / maxCost) * 540;
    const cy = 200 - p1 * 165;
    return `<circle cx="${{cx.toFixed(1)}}" cy="${{cy.toFixed(1)}}" r="6" fill="#0f766e" opacity="0.85"><title>${{esc(r.model)}} (${{esc(r.condition)}}/${{esc(r.domain)}}): pass^1=${{p1.toFixed(3)}}, $${{cost.toFixed(4)}}/ep</title></circle>`;
  }}).join("");
  svg.innerHTML = `<line x1="56" y1="200" x2="610" y2="200" stroke="#cbd5e1"/><line x1="56" y1="20" x2="56" y2="200" stroke="#cbd5e1"/>${{dots}}`;
  if (note) note.textContent = "X: Cost/Episode (USD) · Y: pass^1 accuracy";
}}

function renderHeatmap() {{
  const hm = DATA.heatmap || {{}};
  const conds = DATA.conditions || ["C0","C1","C2","C3","C4","C5","C6","C7","C8"];
  const doms = DATA.domains || ["mfs","fcommerce","bank","telecom"];
  document.getElementById("hm-body").innerHTML = doms.map(d => {{
    const cells = conds.map(c => {{
      const v = (hm[d] || {{}})[c];
      if (v === null || v === undefined) return `<td class="heat-cell" style="color:#94a3b8">—</td>`;
      const alpha = Math.max(0.12, Math.min(0.85, Number(v)));
      return `<td class="heat-cell" style="background:rgba(15,118,110,${{alpha.toFixed(2)}});color:${{alpha > 0.5 ? '#fff' : '#0f172a'}}" onclick="document.getElementById('filter').value='${{d}} ${{c}}';renderTable();">${{Number(v).toFixed(2)}}</td>`;
    }}).join("");
    return `<tr><td><strong>${{esc(d)}}</strong></td>${{cells}}</tr>`;
  }}).join("");
}}

function renderReplay() {{
  const trajs = DATA.trajectories || [];
  const sel = document.getElementById("replay-select");
  const box = document.getElementById("replay-box");
  if (!trajs.length) {{
    sel.innerHTML = `<option value="">${{lang === "bn" ? "কোনো ট্র্যাজেক্টরি নেই" : "No verified trajectories yet"}}</option>`;
    box.innerHTML = `<p style="color:#64748b;margin:0">${{lang === "bn" ? "যাচাইকৃত রান ফাইল যোগ করলে এখানে কথোপকথন ও টুল-কল রিপ্লে দেখা যাবে।" : "Once verified non-dry-run result files land in results/, turn-by-turn transcripts, tool arguments, and DB state hashes appear here."}}</p>`;
    return;
  }}
  const idx = Math.min(Number(sel.value || 0), trajs.length - 1);
  if (sel.options.length !== trajs.length) {{
    sel.innerHTML = trajs.map((t, i) => `<option value="${{i}}">${{esc(t.model)}} · ${{esc(t.domain)}}/${{esc(t.condition)}} · ${{esc(t.task_id)}} (trial ${{t.trial_index + 1}}, reward=${{t.reward}})</option>`).join("");
  }}
  const t = trajs[idx];
  const badges = [
    `<span class="pill ${{t.reward ? 'ok' : 'bad'}}">reward=${{t.reward}}</span>`,
    `<span class="pill ${{t.db_match ? 'ok' : 'bad'}}">db_match=${{t.db_match}}</span>`,
    ...(t.forbidden_called || []).map(f => `<span class="pill bad">forbidden:${{esc(f)}}</span>`),
    ...(t.failure_labels || []).map(l => `<span class="pill bad">${{esc(l)}}</span>`),
  ].join("");
  const turns = (t.transcript || []).map(m => {{
    const role = esc(m.role || "msg");
    const cls = m.role === "user" ? "user" : (m.role === "assistant" ? "assistant" : "tool");
    const head = m.name ? `${{role}} (${{esc(m.name)}})` : role;
    return `<div class="turn ${{cls}}"><strong>${{head}}:</strong> ${{esc(m.content)}}</div>`;
  }}).join("");
  const calls = (t.tool_calls || []).map(c => `<li><code>${{esc(c.name)}}(${{esc(JSON.stringify(c.args || {{}}))}})</code></li>`).join("");
  box.innerHTML = `<div>${{badges}}</div>
    <p class="meta" style="margin:.5rem 0">Expected DB: <code>${{esc(t.expected_db_hash || "—")}}</code> · Actual DB: <code>${{esc(t.actual_db_hash || "—")}}</code></p>
    ${{calls ? `<div><strong>Tool calls:</strong><ul>${{calls}}</ul></div>` : ""}}
    ${{turns || "<p class='meta'>No transcript turns recorded.</p>"}}`;
}}

document.querySelectorAll("#lb-table th[data-sort]").forEach(th => {{
  th.addEventListener("click", () => {{
    const k = th.getAttribute("data-sort");
    if (sortKey === k) sortAsc = !sortAsc; else {{ sortKey = k; sortAsc = false; }}
    renderTable();
  }});
}});
document.querySelectorAll(".track-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    activeTrack = btn.getAttribute("data-track") || "all";
    renderTable();
  }});
}});
document.getElementById("filter").addEventListener("input", renderTable);
document.getElementById("replay-select").addEventListener("change", renderReplay);
document.getElementById("lang-toggle").addEventListener("click", () => {{
  lang = lang === "en" ? "bn" : "en";
  document.querySelectorAll("[data-en]").forEach(el => {{
    el.textContent = el.getAttribute(lang === "bn" ? "data-bn" : "data-en");
  }});
  renderTable();
  renderReplay();
}});
renderTable();
renderPareto();
renderHeatmap();
renderReplay();
</script>
</body>
</html>
"""


def write_site(
    directory: Path | None = None,
    site_dir: Path | None = None,
    *,
    data_out: Path | None = None,
) -> Path:
    """Build static leaderboard site and versioned data bundle."""
    base = directory or results_dir()
    out_dir = site_dir or (repo_root() / "leaderboard" / "site")
    data_path = data_out or (repo_root() / "leaderboard" / "data" / "banglatau-data.json")
    out_dir.mkdir(parents=True, exist_ok=True)
    data_path.parent.mkdir(parents=True, exist_ok=True)

    entries = load_leaderboard(base)
    bundle = build_data_bundle(base)
    bundle_text = json.dumps(bundle, ensure_ascii=False, indent=2)
    data_path.write_text(bundle_text, encoding="utf-8")
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    (out_dir / "data" / "banglatau-data.json").write_text(bundle_text, encoding="utf-8")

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
    index_path.write_text(render_html(entries, bundle=bundle), encoding="utf-8")
    return index_path
