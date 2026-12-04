"""Perturbation invariance: presentation changes, canonical DB/oracle unchanged."""

from __future__ import annotations

from banglatau.core.perturb import Perturbator, canary_hash, perturb_task
from banglatau.domains import load_domain
from banglatau.oracle import replay
from banglatau.runner import RunConfig, run_experiment


def test_perturb_seed_is_deterministic_and_bidirectional() -> None:
    d = load_domain("mfs")
    task = d.tasks[0]
    p1 = Perturbator(7, d.db, d.tasks)
    p2 = Perturbator(7, d.db, d.tasks)
    assert p1.fingerprint() == p2.fingerprint()
    perturbed1 = perturb_task(task, p1)
    perturbed2 = perturb_task(task, p2)
    assert perturbed1.model_dump() == perturbed2.model_dump()
    # expected actions are NOT rewritten; oracle stays canonical
    assert [a.model_dump() for a in task.expected_actions] == [a.model_dump() for a in perturbed1.expected_actions]
    assert perturbed1.final_db_hash == task.final_db_hash
    # instructions/text changed for this task
    assert canary_hash(task) != canary_hash(perturbed1)


def test_alias_args_resolved_to_canonical() -> None:
    d = load_domain("mfs")
    p = Perturbator(7, d.db, d.tasks)
    # every alias resolves back to canonical
    for alias, canonical in p.map.reverse.items():
        if canonical.startswith("+880") or canonical.startswith("0"):
            assert p.resolve_args({"phone": alias})["phone"] == canonical
    # perturbed task replays to identical final db hash
    task = d.tasks[0]
    perturbed = perturb_task(task, p)
    assert replay(perturbed, d).ok is True
    assert replay(perturbed, d).replayed_hash == task.final_db_hash


def test_c11_perturbation_is_oracle_isomorphic() -> None:
    d = load_domain("multi_session")
    p = Perturbator(11, d.db, d.tasks)
    for task in d.tasks[:5]:
        perturbed = perturb_task(task, p)
        assert replay(perturbed, d).ok is True
        assert replay(perturbed, d).replayed_hash == task.final_db_hash


def test_run_experiment_records_perturbation_metadata(tmp_path) -> None:  # type: ignore[no-untyped-def]
    out = tmp_path / "p.json"
    result = run_experiment(
        RunConfig(domain="mfs", condition="C2", agent="mock/perfect", user="mock/user", trials=1, limit=2, perturb_seed=7, dry_run=True),
        out=out,
    )
    assert result["perturb_seed"] == 7
    assert result["perturbation"]["seed"] == 7
    assert result["perturbation"]["map_sha256"].startswith("sha256:")
    assert len(result["perturbation"]["canary_hashes"]) == 2
    assert result["aggregate"]["pass_hat"]["pass^1"] == 1.0
