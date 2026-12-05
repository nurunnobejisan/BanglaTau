"""Leaderboard: collect verified run files and render Markdown + interactive bilingual web UI.

A leaderboard entry exists only when there is a *result file* produced by a real
run — no hand-typed numbers.  ``banglatau leaderboard build`` scans
``results/*.json`` (and ``results/submissions/*.json``), keeps files whose
``dry_run`` flag is false, and writes:

* ``results/leaderboard.json``
* ``results/LEADERBOARD.md``
* ``leaderboard/data/banglatau-data.json``
* ``leaderboard/site/index.html`` (interactive English / বাংলা UI with tabs,
  sortable metrics, Domain × Condition heatmap, Pareto cost vs pass^k chart,
  and Turn-by-Turn Trajectory Replay Viewer with DB state hash diff & badges).
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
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
    "write_static_site",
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
    quarantine_rate: float = 0.0
    taskset_version: str = "v1.0"
    track: str = "core"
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
            "quarantine_rate": self.quarantine_rate,
            "taskset_version": self.taskset_version,
            "track": self.track,
            "notes": self.notes,
            **({"extra": self.extra} if self.extra else {}),
        }


def _infer_track(data: dict[str, Any]) -> str:
    ver = str(data.get("taskset_version", "v1.0"))
    cond = str(data.get("condition_id") or data.get("condition") or "")
    dom = str(data.get("domain") or "")
    if "safe" in ver or data.get("safety_metrics"):
        return "safety"
    if cond == "C9" or "knowledge" in ver:
        return "knowledge"
    if "cross" in dom or data.get("dual_control"):
        return "dual_cross"
    return "core"


def _entry_from_result(data: dict[str, Any]) -> LeaderboardEntry | None:
    if not set(data) >= _REQUIRED_KEYS:
        return None
    agg = data.get("aggregate") or {}
    if not isinstance(agg, dict):
        return None
    try:
        pass_hat = {str(k): float(v) for k, v in (agg.get("pass_hat") or {}).items()}
        qrate = float(data.get("quarantine_rate", agg.get("quarantine_rate", 0.0)) or 0.0)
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
            quarantine_rate=qrate,
            taskset_version=str(data.get("taskset_version", "v1.0")),
            track=_infer_track(data),
        )
    except (TypeError, ValueError, AttributeError):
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


def _extract_replays(data: dict[str, Any], limit_per_file: int = 8) -> list[dict[str, Any]]:
    replays: list[dict[str, Any]] = []
    for task_id, trials in sorted((data.get("tasks") or {}).items()):
        if len(replays) >= limit_per_file:
            break
        if not trials:
            continue
        t0 = trials[0]
        detail = t0.get("detail") or {}
        if not detail.get("transcript"):
            continue
        replays.append(
            {
                "run_id": data.get("run_id"),
                "model": data.get("agent_model"),
                "domain": data.get("domain"),
                "condition": data.get("condition_id") or data.get("condition"),
                "task_id": task_id,
                "reward": t0.get("reward", 0),
                "db_match": t0.get("db_match", False),
                "expected_db_hash": detail.get("expected_db_hash", ""),
                "actual_db_hash": detail.get("actual_db_hash", ""),
                "failure_labels": t0.get("failure_labels", []),
                "role_history": detail.get("role_history", []),
                "session_markers": detail.get("session_markers", []),
                "attachments": detail.get("attachments", []),
                "transcript": detail.get("transcript", []),
            }
        )
    return replays


def collect_results(
    directory: Path | None = None,
    *,
    rejected: list[dict[str, str]] | None = None,
    validate_provenance: bool = False,
    replays_out: list[dict[str, Any]] | None = None,
) -> list[LeaderboardEntry]:
    """Scan ``results/*.json`` (and ``submissions/*.json``) for real run files."""
    base = directory or results_dir()
    if not base.exists():
        return []
    candidates = sorted(base.glob("*.json"))
    sub_dir = base / "submissions"
    if sub_dir.is_dir():
        candidates.extend(sorted(sub_dir.glob("*.json")))

    entries: list[LeaderboardEntry] = []
    for path in candidates:
        if path.name in {"leaderboard.json", "compare.json", "calibration_report.json"}:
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
            if data.get("safety_metrics"):
                entry.extra["safety_metrics"] = data["safety_metrics"]
            if data.get("knowledge_metrics"):
                entry.extra["knowledge_metrics"] = data["knowledge_metrics"]
            entries.append(entry)
            if replays_out is not None:
                replays_out.extend(_extract_replays(data))
    return entries


def build_leaderboard(
    directory: Path | None = None,
    *,
    site_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Build and persist ``results/leaderboard.json`` and interactive web UI."""
    base = directory or results_dir()
    rejected: list[dict[str, str]] = []
    replays: list[dict[str, Any]] = []
    entries = collect_results(
        base, rejected=rejected, validate_provenance=True, replays_out=replays
    )
    entries.sort(key=lambda e: (e.taskset_version, e.condition, e.domain, -e.pass1, e.model))
    entry_dicts = [e.as_dict() for e in entries]
    by_version: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_track: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ed in entry_dicts:
        by_version[ed["taskset_version"]].append(ed)
        by_track[ed.get("track", "core")].append(ed)
    payload = {
        "schema_version": 2,
        "banglatau_version": __version__,
        "generated_from": "results/*.json (dry_run=false only)",
        "entries": entry_dicts,
        "by_version": dict(by_version),
        "by_track": dict(by_track),
        "replays": replays[:60],
        "rejected": rejected,
    }
    base.mkdir(parents=True, exist_ok=True)
    (base / "leaderboard.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if directory is None or site_root is not None:
        write_static_site(payload, root=site_root)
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
    "> files in `results/`; nothing here is hand-typed. Run `uv run banglatau run`\n"
    "> with a model you have access to, then `uv run banglatau leaderboard build`.\n"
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
        "| Model | User sim | Cond | Domain | pass^1 | Δ vs C0 | pass^2 | pass^3 | Lang fidelity | Quarantine | Tasks | Date |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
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
            "| {model} | {user} | {cond} | {domain} | {p1} | {delta} | {p2} | {p3} | {fid} | {q} | {n} | {date} |".format(
                model=row.get("model", "?"),
                user=row.get("user_model", "?"),
                cond=row.get("condition", "?"),
                domain=row.get("domain", "?"),
                p1=_fmt(p1_val),
                delta=delta_str,
                p2=_fmt(ph.get("pass^2")),
                p3=_fmt(ph.get("pass^3")),
                fid=_fmt(fidelity),
                q=_fmt(row.get("quarantine_rate", 0.0)),
                n=row.get("n_tasks", "?"),
                date=str(row.get("created_at", ""))[:10],
            )
        )
    lines.append(
        "\n_Generated by `uv run banglatau leaderboard build`. Rows are sorted by condition, "
        "domain and pass^1. Quarantined infra faults are excluded from denominators._\n"
    )
    return "\n".join(lines)


_UI_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BanglaTau 🇧🇩 Interactive Leaderboard & Replay</title>
<style>
  :root { --bg:#f8fafc; --card:#ffffff; --fg:#0f172a; --muted:#475569; --border:#e2e8f0; --accent:#047857; --bad:#b91c1c; }
  body { font-family: system-ui, -apple-system, sans-serif; margin: 0; background: var(--bg); color: var(--fg); }
  header { background: #064e3b; color: #fff; padding: 1.5rem 2rem; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:1rem; }
  header h1 { margin: 0; font-size: 1.5rem; }
  header p { margin: .25rem 0 0; opacity: .9; font-size: .95rem; }
  .lang-btn { background:#fff; color:#064e3b; border:none; border-radius:6px; padding:.45rem .85rem; font-weight:600; cursor:pointer; }
  main { max-width: 1200px; margin: 1.5rem auto; padding: 0 1rem; }
  .tabs { display:flex; gap:.5rem; flex-wrap:wrap; margin-bottom:1rem; }
  .tab { padding:.5rem 1rem; border:1px solid var(--border); background:var(--card); border-radius:6px; cursor:pointer; font-weight:600; }
  .tab.active { background:var(--accent); color:#fff; border-color:var(--accent); }
  .card { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:1.25rem; margin-bottom:1.25rem; }
  .empty { border-left: 4px solid #f59e0b; padding: 1rem; background: #fffbeb; border-radius: 6px; }
  table { width:100%; border-collapse:collapse; font-size:.9rem; }
  th, td { padding:.6rem .7rem; border-bottom:1px solid var(--border); text-align:left; }
  th { cursor:pointer; user-select:none; background:#f1f5f9; }
  .badge { display:inline-block; padding:.15rem .45rem; border-radius:4px; font-size:.75rem; font-weight:600; margin-right:.25rem; background:#fee2e2; color:var(--bad); }
  .badge.ok { background:#dcfce7; color:#166534; }
  . badge-role { background:#e0e7ff; color:#3730a3; }
  .turn { padding:.6rem .8rem; border-radius:6px; margin:.4rem 0; border:1px solid var(--border); }
  .turn.user { background:#f0fdf4; }
  .turn.assistant { background:#eff6ff; }
  .turn.tool { background:#f8fafc; font-family:monospace; font-size:.82rem; }
  .grid2 { display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:1rem; }
  svg { width:100%; height:240px; border:1px solid var(--border); border-radius:6px; background:#fff; }
</style>
</head>
<body>
<header>
  <div>
    <h1 id="title-text">BanglaTau 🇧🇩 Leaderboard &amp; Trajectory Replay</h1>
    <p id="sub-text">Executable Bangla/Banglish agent benchmark across C0–C9 · Zero fabricated numbers</p>
  </div>
  <button class="lang-btn" id="lang-toggle" onclick="toggleLang()">বাংলা / English</button>
</header>
<main>
  <div class="tabs" id="track-tabs">
    <button class="tab active" data-track="core" onclick="setTrack('core')">Core (C0–C8)</button>
    <button class="tab" data-track="dual_cross" onclick="setTrack('dual_cross')">Dual-Control &amp; Cross-Domain</button>
    <button class="tab" data-track="safety" onclick="setTrack('safety')">Safety (v3.0-safe)</button>
    <button class="tab" data-track="knowledge" onclick="setTrack('knowledge')">Knowledge RAG (C9)</button>
  </div>

  <div class="card" id="table-section"></div>

  <div class="grid2">
    <div class="card">
      <h3 id="heatmap-title">Domain × Condition Heatmap (pass^1)</h3>
      <div id="heatmap-box"></div>
    </div>
    <div class="card">
      <h3 id="pareto-title">Pareto Frontier: Cost (USD) vs pass^1 / pass^4</h3>
      <div id="pareto-box"></div>
    </div>
  </div>

  <div class="card">
    <h3 id="replay-title">Turn-by-Turn Trajectory Replay &amp; DB Hash Diff</h3>
    <div id="replay-box"></div>
  </div>
</main>
<script id="bt-data" type="application/json">__PAYLOAD_JSON__</script>
<script>
const DATA = JSON.parse(document.getElementById('bt-data').textContent);
let LANG = 'en';
let TRACK = 'core';
let SORT_KEY = 'pass1';
let SORT_DESC = true;

const I18N = {
  en: {
    title: 'BanglaTau 🇧🇩 Leaderboard & Trajectory Replay',
    sub: 'Executable Bangla/Banglish agent benchmark across C0–C9 · Zero fabricated numbers',
    empty: 'No verified results yet. Every metric is generated deterministically from real runs in results/*.json (dry_run=false). Mock runs are strictly excluded.',
    heatmap: 'Domain × Condition Heatmap (pass^1)',
    pareto: 'Pareto Frontier: Cost (USD) vs pass^1 / pass^4',
    replay: 'Turn-by-Turn Trajectory Replay & DB Hash Diff',
    noReplay: 'No verified trajectories available yet. Run a real model evaluation to inspect turn-by-turn replays.'
  },
  bn: {
    title: 'BanglaTau 🇧🇩 লিডারবোর্ড ও ট্র্যাজেক্টরি রিপ্লে',
    sub: 'C0–C9 শর্তে বাংলা ও বাংলিশ এজেন্ট বেঞ্চমার্ক · কোনো কাল্পনিক বা বানানো সংখ্যা নেই',
    empty: 'এখনও কোনো যাচাইকৃত ফলাফল নেই। প্রতিটি সংখ্যা results/*.json (dry_run=false) এর আসল রান থেকে স্বয়ংক্রিয়ভাবে তৈরি। Mock রান সম্পূর্ণ বাদ দেওয়া হয়।',
    heatmap: 'ডোমেইন × শর্ত হিটম্যাপ (pass^1)',
    pareto: 'প্যারেটো ফ্রন্টিয়ার: খরচ (USD) বনাম pass^1 / pass^4',
    replay: 'টার্ন-বাই-টার্ন কথোপকথন রিপ্লে ও ডেটাবেস হ্যাশ তুলনা',
    noReplay: 'এখনও কোনো যাচাইকৃত ট্র্যাজেক্টরি নেই। আসল মডেল রান যোগ হলে এখানে প্রতিটি টার্ন ও ডিবি হ্যাশ দেখা যাবে।'
  }
};

function toggleLang() {
  LANG = LANG === 'en' ? 'bn' : 'en';
  renderAll();
}

function setTrack(t) {
  TRACK = t;
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.track === t));
  renderAll();
}

function sortBy(k) {
  if (SORT_KEY === k) SORT_DESC = !SORT_DESC;
  else { SORT_KEY = k; SORT_DESC = true; }
  renderAll();
}

function fmt(v) {
  return (v === undefined || v === null || Number.isNaN(Number(v))) ? '—' : Number(v).toFixed(3);
}

function renderAll() {
  const t = I18N[LANG];
  document.getElementById('title-text').textContent = t.title;
  document.getElementById('sub-text').textContent = t.sub;
  document.getElementById('heatmap-title').textContent = t.heatmap;
  document.getElementById('pareto-title').textContent = t.pareto;
  document.getElementById('replay-title').textContent = t.replay;

  const entries = (DATA.entries || []).filter(e => (e.track || 'core') === TRACK);
  const c0Map = {};
  (DATA.entries || []).forEach(e => {
    if (e.condition === 'C0') c0Map[e.model + '|' + e.domain] = (e.pass_hat || {})['pass^1'];
  });

  const box = document.getElementById('table-section');
  if (!entries.length) {
    box.innerHTML = `<div class="empty"><strong>${t.empty}</strong></div>`;
  } else {
    const enriched = entries.map(e => {
      const p1 = (e.pass_hat || {})['pass^1'] ?? 0;
      const p4 = (e.pass_hat || {})['pass^4'] ?? null;
      const c0 = c0Map[e.model + '|' + e.domain];
      const delta = (c0 !== undefined && e.condition !== 'C0') ? (p1 - c0) : null;
      const fid = (e.fidelity || {}).script_match ?? 0;
      return { ...e, pass1: p1, pass4: p4, delta, fid };
    });
    enriched.sort((a, b) => {
      const av = a[SORT_KEY] ?? -999, bv = b[SORT_KEY] ?? -999;
      return SORT_DESC ? (bv > av ? 1 : -1) : (av > bv ? 1 : -1);
    });
    const rows = enriched.map(r => `<tr>
      <td>${r.model}</td><td>${r.condition}</td><td>${r.domain}</td>
      <td>${fmt(r.pass1)}</td><td>${fmt(r.pass4)}</td>
      <td>${r.delta === null ? '—' : (r.delta >= 0 ? '+' : '') + r.delta.toFixed(3)}</td>
      <td>${fmt(r.fid)}</td><td>${fmt(r.quarantine_rate)}</td>
      <td>$${Number(r.cost_usd || 0).toFixed(4)}</td>
    </tr>`).join('');
    box.innerHTML = `<table><thead><tr>
      <th onclick="sortBy('model')">Model</th>
      <th onclick="sortBy('condition')">Cond</th>
      <th onclick="sortBy('domain')">Domain</th>
      <th onclick="sortBy('pass1')">pass^1</th>
      <th onclick="sortBy('pass4')">pass^4</th>
      <th onclick="sortBy('delta')">C0→Cx Δ</th>
      <th onclick="sortBy('fid')">Fidelity</th>
      <th onclick="sortBy('quarantine_rate')">Quarantine</th>
      <th onclick="sortBy('cost_usd')">Cost</th>
    </tr></thead><tbody>${rows}</tbody></table>`;
  }

  renderHeatmap(entries, t);
  renderPareto(entries, t);
  renderReplays(t);
}

function renderHeatmap(entries, t) {
  const hb = document.getElementById('heatmap-box');
  if (!entries.length) { hb.innerHTML = `<p style="color:var(--muted)">${t.empty}</p>`; return; }
  const doms = [...new Set(entries.map(e => e.domain))].sort();
  const conds = [...new Set(entries.map(e => e.condition))].sort();
  const cell = {};
  entries.forEach(e => { cell[e.domain + '|' + e.condition] = (e.pass_hat || {})['pass^1'] ?? 0; });
  let html = '<table><thead><tr><th>Domain \\ Cond</th>' + conds.map(c => `<th>${c}</th>`).join('') + '</tr></thead><tbody>';
  doms.forEach(d => {
    html += `<tr><td><strong>${d}</strong></td>` + conds.map(c => {
      const v = cell[d + '|' + c];
      const bg = v === undefined ? '#f8fafc' : `rgba(4,120,87,${0.12 + 0.75 * v})`;
      return `<td style="background:${bg}">${v === undefined ? '—' : v.toFixed(2)}</td>`;
    }).join('') + '</tr>';
  });
  hb.innerHTML = html + '</tbody></table>';
}

function renderPareto(entries, t) {
  const pb = document.getElementById('pareto-box');
  if (!entries.length) { pb.innerHTML = `<p style="color:var(--muted)">${t.empty}</p>`; return; }
  const maxCost = Math.max(0.01, ...entries.map(e => Number(e.cost_usd || 0)));
  const circles = entries.map(e => {
    const x = 40 + (Number(e.cost_usd || 0) / maxCost) * 320;
    const y = 200 - ((e.pass_hat || {})['pass^1'] ?? 0) * 170;
    return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="5" fill="#047857"><title>${e.model} (${e.condition}): pass^1=${fmt((e.pass_hat||{})['pass^1'])}, $${e.cost_usd}</title></circle>`;
  }).join('');
  pb.innerHTML = `<svg viewBox="0 0 400 230">
    <line x1="40" y1="200" x2="380" y2="200" stroke="#94a3b8"/>
    <line x1="40" y1="20" x2="40" y2="200" stroke="#94a3b8"/>
    <text x="190" y="222" font-size="11" fill="#475569">Cost (USD)</text>
    <text x="8" y="115" font-size="11" fill="#475569">pass^1</text>
    ${circles}
  </svg>`;
}

function renderReplays(t) {
  const rb = document.getElementById('replay-box');
  const reps = DATA.replays || [];
  if (!reps.length) { rb.innerHTML = `<p style="color:var(--muted)">${t.noReplay}</p>`; return; }
  const opts = reps.map((r, i) => `<option value="${i}">${r.model} · ${r.domain} · ${r.condition} · ${r.task_id}</option>`).join('');
  rb.innerHTML = `<select id="rep-sel" onchange="showReplay(this.value)" style="padding:.4rem;margin-bottom:.75rem">${opts}</select><div id="rep-detail"></div>`;
  showReplay(0);
}

function showReplay(idx) {
  const r = (DATA.replays || [])[idx];
  if (!r) return;
  const badges = (r.failure_labels || []).length
    ? r.failure_labels.map(f => `<span class="badge">${f}</span>`).join('')
    : '<span class="badge ok">PASS</span>';
  const roles = (r.role_history || []).map(x => `<span class="badge badge-role">${x}</span>`).join('');
  const dbDiff = `<div style="font-family:monospace;font-size:.8rem;margin:.5rem 0;padding:.5rem;background:#f1f5f9;border-radius:4px">
    Expected DB: ${r.expected_db_hash || '—'}<br>
    Actual DB:&nbsp;&nbsp; ${r.actual_db_hash || '—'} (${r.db_match ? 'MATCH' : 'MISMATCH'})
  </div>`;
  const turns = (r.transcript || []).map((m, ti) => {
    const sess = (r.session_markers || []).includes(ti) ? `<div style="text-align:center;font-size:.75rem;color:#64748b;margin:.4rem 0">— Session Boundary —</div>` : '';
    const cls = m.role === 'user' ? 'user' : (m.role === 'assistant' ? 'assistant' : 'tool');
    return `${sess}<div class="turn ${cls}"><strong>${m.role}${m.name ? ' ('+m.name+')' : ''}:</strong> ${String(m.content || '').replace(/</g,'&lt;')}</div>`;
  }).join('');
  document.getElementById('rep-detail').innerHTML = `<div>${badges} ${roles}</div>${dbDiff}${turns}`;
}

renderAll();
</script>
</body>
</html>
"""


def render_html(payload: dict[str, Any]) -> str:
    """Render the interactive bilingual HTML leaderboard and replay viewer."""
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return _UI_TEMPLATE.replace("__PAYLOAD_JSON__", safe_json)


def write_static_site(payload: dict[str, Any], *, root: Path | None = None) -> tuple[Path, Path]:
    """Write ``leaderboard/data/banglatau-data.json`` and ``leaderboard/site/index.html``."""
    base = root or (repo_root() / "leaderboard")
    data_path = base / "data" / "banglatau-data.json"
    html_path = base / "site" / "index.html"
    data_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    data_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    html_path.write_text(render_html(payload), encoding="utf-8")
    return data_path, html_path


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
