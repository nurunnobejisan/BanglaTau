"""Tests for v4.0 Phase 3: BanglaTau-Chrono multi-session longitudinal track."""

from __future__ import annotations

from pathlib import Path

from banglatau.chrono import run_chrono_episode
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle_all
from banglatau.tasksets import verify_taskset

ROOT = Path(__file__).resolve().parent.parent
CHRONO_DOMAINS = ROOT / "eval" / "v4.0-chrono" / "domains"


def test_v4_chrono_manifest_and_oracle_24_tasks() -> None:
    res = verify_taskset("v4.0-chrono")
    assert res["ok"] is True
    assert res["total_tasks"] == 24

    rep = run_oracle_all(root=CHRONO_DOMAINS)
    for results in rep.values():
        for r in results:
            assert r.ok, f"{r.task_id} failed: {r.error}"


def test_chrono_episode_wipes_context_and_fires_async_events() -> None:
    dom = load_domain("mfs", root=CHRONO_DOMAINS)
    task = dom.tasks[0]
    run_res = run_chrono_episode(task, dom, get_condition("C2"))
    assert run_res.context_wiped_between_sessions is True
    assert len(run_res.session_transcripts) == 2
    assert len(run_res.events_fired) == 1
    assert run_res.score.db_match is True
    assert run_res.score.reward == 1

    # Verify same end-to-end persistence for utility overdue->emergency credit->vend flow
    udom = load_domain("utility", root=CHRONO_DOMAINS)
    ures = run_chrono_episode(udom.tasks[0], udom, get_condition("C1"))
    assert ures.score.db_match is True
    assert ures.score.reward == 1
