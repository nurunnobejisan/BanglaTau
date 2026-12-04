"""Anti-contamination audit: static vs perturbed oracle replay.

For every domain/task, compute a canary hash, build a deterministic
perturbation (names, +8801 phones, BDT amounts, dates, ids), replay the golden
actions on canonical state, and verify the perturbed *presentation* is
oracle-isomorphic.  Writes/updates a ``contamination`` section in
``web/public/data/banglatau-data.json``.  Cost is $0; no LLM is called.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

try:  # allow running as `uv run python scripts/audit_contamination.py`
    from banglatau.core.perturb import Perturbator, canary_hash, perturb_task
    from banglatau.domains import list_domains, load_domain
    from banglatau.oracle import replay
except Exception:  # pragma: no cover
    import sys

    sys.path.insert(0, str(ROOT))
    from banglatau.core.perturb import Perturbator, canary_hash, perturb_task
    from banglatau.domains import list_domains, load_domain
    from banglatau.oracle import replay

DEFAULT_OUT = ROOT / "web" / "public" / "data" / "banglatau-data.json"


def _domains(names: list[str] | None) -> list[str]:
    if names:
        return names
    return list_domains() + (["multi_session"] if (ROOT / "tasks" / "c11_multi_session" / "tasks.jsonl").exists() else [])


def audit_domain(name: str, seed: int, *, limit: int | None = None) -> dict[str, Any]:
    domain = load_domain(name)
    tasks = domain.tasks[:limit] if limit is not None else domain.tasks
    perturbator = Perturbator(seed, domain.db, tasks)
    rows: list[dict[str, Any]] = []
    for task in tasks:
        static_canary = canary_hash(task)
        perturbed = perturb_task(task, perturbator)
        perturbed_canary = canary_hash(perturbed)
        static_oracle = replay(task, domain)
        perturbed_oracle = replay(perturbed, domain)
        rows.append(
            {
                "task_id": task.id,
                "static_canary": static_canary,
                "perturbed_canary": perturbed_canary,
                "canary_changed": static_canary != perturbed_canary,
                "static_oracle_ok": static_oracle.ok,
                "perturbed_oracle_ok": perturbed_oracle.ok,
                "oracle_isomorphic": static_oracle.ok == perturbed_oracle.ok
                and static_oracle.replayed_hash == perturbed_oracle.replayed_hash,
            }
        )
    n = len(rows)
    static_score = sum(1 for r in rows if r["static_oracle_ok"]) / n if n else None
    perturbed_score = sum(1 for r in rows if r["perturbed_oracle_ok"]) / n if n else None
    return {
        "domain": name,
        "n_tasks": n,
        "seed": seed,
        "map_sha256": perturbator.fingerprint(),
        "static_oracle_pass": static_score,
        "perturbed_oracle_pass": perturbed_score,
        "contamination_delta": (static_score - perturbed_score) if static_score is not None and perturbed_score is not None else None,
        "canary_change_rate": sum(1 for r in rows if r["canary_changed"]) / n if n else None,
        "oracle_isomorphic_rate": sum(1 for r in rows if r["oracle_isomorphic"]) / n if n else None,
        "tasks": rows,
    }


def audit_contamination(
    *,
    domains: list[str] | None = None,
    seeds: list[int] | None = None,
    limit: int | None = None,
    out: Path | None = None,
    update_web: bool = True,
) -> dict[str, Any]:
    seeds = seeds or [7]
    by_seed: list[dict[str, Any]] = []
    for seed in seeds:
        for domain in _domains(domains):
            by_seed.append(audit_domain(domain, seed, limit=limit))
    n_tasks = sum(d["n_tasks"] for d in by_seed)
    static = sum(1 for d in by_seed for r in d["tasks"] if r["static_oracle_ok"])
    perturbed = sum(1 for d in by_seed for r in d["tasks"] if r["perturbed_oracle_ok"])
    contamination = {
        "available": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cost_usd": 0.0,
        "seeds": seeds,
        "n_domains": len({d["domain"] for d in by_seed}),
        "n_tasks": n_tasks,
        "static_oracle_pass": static / n_tasks if n_tasks else None,
        "perturbed_oracle_pass": perturbed / n_tasks if n_tasks else None,
        "contamination_delta": (static - perturbed) / n_tasks if n_tasks else None,
        "canary_change_rate": sum(1 for d in by_seed for r in d["tasks"] if r["canary_changed"]) / n_tasks if n_tasks else None,
        "oracle_isomorphic_rate": sum(1 for d in by_seed for r in d["tasks"] if r["oracle_isomorphic"]) / n_tasks if n_tasks else None,
        "by_seed_domain": by_seed,
        "notes": (
            "Static tasks are byte-for-byte frozen. Perturbation rewrites presentation only; "
            "tool args are resolved back to canonical values and final DB hashes/oracle assertions stay identical. "
            "contamination_delta = static_oracle_pass - perturbed_oracle_pass; a memorization-only model should drop on perturbed."
        ),
    }
    if update_web:
        target = out or DEFAULT_OUT
        data: dict[str, Any] = {}
        if target.exists():
            try:
                data = json.loads(target.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}
        data["contamination"] = contamination
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(target)
    return contamination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", action="append", default=None, help="domain (repeatable); default all")
    parser.add_argument("--seed", action="append", type=int, default=None, help="perturb seed (repeatable); default 7")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--no-web", action="store_true", help="do not update banglatau-data.json")
    args = parser.parse_args(argv)
    report = audit_contamination(
        domains=args.domain,
        seeds=args.seed or [7],
        limit=args.limit,
        out=Path(args.out),
        update_web=not args.no_web,
    )
    print(json.dumps({k: v for k, v in report.items() if k != "by_seed_domain"}, ensure_ascii=False, indent=2))
    print(f"wrote contamination section to {args.out}" if not args.no_web else "did not update web data")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
