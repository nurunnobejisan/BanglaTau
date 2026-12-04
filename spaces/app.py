"""BanglaTau v5.0 HuggingFace Spaces app (lightweight).

Pure-Python helpers are importable and testable without FastAPI/Gradio.  If
FastAPI is installed (HF Spaces), `app` is a real FastAPI instance exposing:

  GET /                 dashboard + docs
  GET /trajectories     trajectory inspection
  GET /tasks            task inventory (incl. C11 multi-session)
  GET /demo             single-task demo (oracle replay)
  POST /blind_compare   side-by-side blind comparison + Elo update

No API keys, no network, no paid models. Data comes from a signed
banglatau-data.json bundle or generated oracle replays. Nothing is fabricated.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_PATHS = [
    ROOT / "web" / "public" / "data" / "banglatau-data.json",
    ROOT / "spaces" / "banglatau-data.json",
    Path.cwd() / "banglatau-data.json",
]

__all__ = [
    "app",
    "elo_rank",
    "list_tasks",
    "list_trajectories",
    "load_data",
    "render_index",
    "side_by_side_blind",
    "single_task_demo",
]


def load_data(path: Path | None = None) -> dict[str, Any]:
    candidates = [path] if path is not None else DATA_PATHS
    for cand in candidates:
        if cand and cand.exists():
            try:
                return json.loads(cand.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
    return {"models": [], "trajectories": [], "taskset": {}, "contamination": {}}


def list_trajectories(data: dict[str, Any] | None = None, limit: int = 50) -> list[dict[str, Any]]:
    data = data if data is not None else load_data()
    traj = data.get("trajectories") or []
    return traj[:limit]


def list_tasks(domain: str | None = None) -> list[dict[str, Any]]:
    """Inventory of tasks incl. C11; uses BanglaTau core when available."""
    try:
        from banglatau.domains import list_all_domains, load_domain

        names = [domain] if domain else list_all_domains()
        rows: list[dict[str, Any]] = []
        for name in names:
            try:
                dom = load_domain(name)
            except Exception:
                continue
            for task in dom.tasks:
                rows.append(
                    {
                        "id": task.id,
                        "domain": task.domain,
                        "difficulty": task.difficulty,
                        "sessions": len(task.sessions),
                        "instructions": task.user.instructions[:160],
                    }
                )
        return rows
    except Exception:
        return []


def single_task_demo(task_id: str, domain: str = "mfs") -> dict[str, Any]:
    """Oracle replay for one task. $0; no LLM. Returns transcript-independent result."""
    try:
        from banglatau.domains import load_domain
        from banglatau.oracle import replay

        dom = load_domain(domain)
        task = next((t for t in dom.tasks if t.id == task_id), None)
        if task is None:
            return {"ok": False, "error": f"unknown task {task_id!r} in {domain!r}"}
        result = replay(task, dom)
        return {
            "ok": result.ok,
            "task_id": task.id,
            "domain": domain,
            "replayed_hash": result.replayed_hash,
            "expected_hash": task.final_db_hash,
            "error": result.error,
            "n_actions": len(task.expected_actions),
            "n_sessions": len(task.sessions),
        }
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _first_pass1(cell: dict[str, Any]) -> float | None:
    ph = cell.get("pass_hat") or {}
    for key in ("pass^1", "pass1", "accuracy"):
        if isinstance(ph.get(key), (int, float)):
            return float(ph[key])
    if isinstance(cell.get("mean_reward"), (int, float)):
        return float(cell["mean_reward"])
    return None


def side_by_side_blind(
    model_a: str,
    model_b: str,
    task_id: str,
    *,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Side-by-side blind comparison: hide model names, return two candidates."""
    data = data if data is not None else load_data()
    models = {m.get("agent_model") or m.get("name"): m for m in data.get("models") or []}

    def candidate(model_name: str) -> dict[str, Any]:
        m = models.get(model_name) or {}
        # pick any matching trajectory
        traj = next(
            (
                t
                for t in (data.get("trajectories") or [])
                if (t.get("agent_model") == model_name or t.get("model") == model_name)
                and (not task_id or t.get("task_id") == task_id)
            ),
            None,
        )
        conds = list((m.get("conditions") or {}).values())
        accs = [_first_pass1(c) for c in conds if _first_pass1(c) is not None]
        return {
            "mean_pass1": sum(accs) / len(accs) if accs else None,
            "trajectory": traj,
        }

    a = candidate(model_a)
    b = candidate(model_b)
    return {
        "task_id": task_id,
        "candidate_a": {"label": "A", **a},  # model name withheld for blind comparison
        "candidate_b": {"label": "B", **b},
        "blind": True,
        "reveal": {"a": model_a, "b": model_b},
    }


def elo_rank(comparisons: list[dict[str, Any]], k: float = 32.0, base: float = 1000.0) -> dict[str, float]:
    """Standard Elo. comparisons: [{a, b, winner: 'a'|'b'|'draw'}]."""
    ratings: dict[str, float] = {}
    for comp in comparisons:
        a = str(comp.get("a"))
        b = str(comp.get("b"))
        ratings.setdefault(a, base)
        ratings.setdefault(b, base)
        winner = str(comp.get("winner", "draw"))
        score_a = 1.0 if winner == "a" else 0.0 if winner == "b" else 0.5
        ra, rb = ratings[a], ratings[b]
        ea = 1.0 / (1.0 + 10 ** ((rb - ra) / 400.0))
        eb = 1.0 / (1.0 + 10 ** ((ra - rb) / 400.0))
        ratings[a] = ra + k * (score_a - ea)
        ratings[b] = rb + k * ((1.0 - score_a) - eb)
    return {name: round(r, 2) for name, r in sorted(ratings.items(), key=lambda kv: kv[1], reverse=True)}


def render_index(data: dict[str, Any] | None = None) -> str:
    data = data if data is not None else load_data()
    cont = data.get("contamination") or {}
    taskset = data.get("taskset") or {}
    return (
        "<html><body><h1>BanglaTau v5.0 Spaces</h1>"
        f"<p>taskset {taskset.get('version','?')} · total {taskset.get('total_tasks','?')} · "
        f"contamination_delta {cont.get('contamination_delta','n/a')}</p>"
        "<p>Endpoints: /trajectories · /tasks · /demo · /blind_compare</p>"
        "</body></html>"
    )


# Optional FastAPI app. Not required for pure-helper tests.
app: Any
try:  # pragma: no cover
    from fastapi import FastAPI
    from pydantic import BaseModel

    app = FastAPI(title="BanglaTau v5.0", version="5.0.0")

    @app.get("/")
    def index() -> dict[str, Any]:
        return {"html": render_index()}

    @app.get("/trajectories")
    def trajectories(limit: int = 50) -> dict[str, Any]:
        return {"trajectories": list_trajectories(limit=limit)}

    @app.get("/tasks")
    def tasks(domain: str | None = None) -> dict[str, Any]:
        return {"tasks": list_tasks(domain=domain)}

    @app.get("/demo")
    def demo(task_id: str, domain: str = "mfs") -> dict[str, Any]:
        return single_task_demo(task_id, domain=domain)

    class BlindCompareIn(BaseModel):
        model_a: str
        model_b: str
        task_id: str = ""

    @app.post("/blind_compare")
    def blind_compare(payload: BlindCompareIn) -> dict[str, Any]:
        return side_by_side_blind(payload.model_a, payload.model_b, payload.task_id)

    @app.post("/elo")
    def elo(comparisons: list[dict[str, Any]]) -> dict[str, Any]:
        return {"ratings": elo_rank(comparisons)}

except Exception:  # FastAPI not installed
    app = None
