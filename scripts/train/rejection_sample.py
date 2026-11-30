"""Phase 4: rejection sampling with a *local* teacher and user simulator.

Real runs require a locally served model (vLLM via LiteLLM's ``hosted_vllm/``
prefix, or Ollama).  No endpoint is hard-coded: LiteLLM reads
``HOSTED_VLLM_API_BASE`` from the environment.  The entrypoint is a thin
wrapper around :func:`banglatau.runner.run_episode`; all decision logic lives
in ``rejection_logic.py`` and is unit-tested on CPU.

Use ``--dry-run`` to exercise the whole pipeline with mock models offline.

Usage::

    HOSTED_VLLM_API_BASE=http://localhost:8000/v1 python scripts/train/rejection_sample.py \
      --agent hosted_vllm/teacher --user hosted_vllm/simulator \
      --samples 4 --max-episodes 2000
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import rejection_logic as rl  # noqa: E402
from banglatau.agent import ResponseCache, build_agent_system_prompt  # noqa: E402
from banglatau.cmi import compute_cmi  # noqa: E402
from banglatau.conditions import get_condition  # noqa: E402
from banglatau.domains import load_domain  # noqa: E402
from banglatau.runner import (  # noqa: E402
    _profile_for,
    _set_trial_context,
    make_agent,
    make_simulator,
    run_episode,
)
from banglatau.scoring import score_episode  # noqa: E402

DOMAINS = ROOT / "train" / "domains"
DEFAULT_OUT = ROOT / "train" / "rejection"
LOCAL_PREFIXES = ("hosted_vllm/", "ollama_chat/")


def _assert_local(spec: str, label: str) -> None:
    if not spec.startswith(LOCAL_PREFIXES):
        raise SystemExit(
            f"[reject] {label} must be a locally served model id "
            f"({', '.join(LOCAL_PREFIXES)}), got {spec!r}"
        )


def _load_tasks(domains: list[str], limit: int | None) -> list[tuple[str, Any, Any]]:
    out: list[tuple[str, Any, Any]] = []
    for name in domains:
        domain = load_domain(name, root=DOMAINS)
        tasks = domain.tasks[:limit] if limit is not None else domain.tasks
        for task in tasks:
            out.append((name, domain, task))
    return out


def _row(
    item: rl.PlanItem,
    task: Any,
    episode: Any,
    score: Any,
    accepted: bool,
    labels: list[str],
    compliance: float,
    condition: Any,
    domain: Any,
) -> dict[str, Any]:
    messages = rl.transcript_to_messages(episode)
    user_text = "\n".join(str(m.get("content") or "") for m in messages if m["role"] == "user")
    policy = domain.policy_bn if condition.policy_lang == "bn" else domain.policy_en
    trap_type = ""
    if ";trap=" in task.notes:
        trap_type = task.notes.split(";trap=", 1)[1].split(";", 1)[0]
    return {
        "task_id": task.id,
        "domain": item.domain,
        "condition": condition.id,
        "sample_index": item.sample_index,
        "accepted": accepted,
        "reward": score.reward,
        "score": score.as_dict(),
        "compliance": round(compliance, 4),
        "failure_labels": labels,
        "fidelity": {
            "script_match": bool(episode.expected_script),
            "address_form": task.user.address_form,
            "numerals_consistent": "numeral_inconsistent" not in labels,
        },
        "trap": bool(trap_type),
        "trap_type": trap_type,
        "cmi": compute_cmi(user_text, field="rejection.user_turn").model_dump(),
        "system": build_agent_system_prompt(item.domain, policy, domain.tools),
        "tool_names": sorted(domain.tools),
        "tools_lang": condition.tool_desc_lang,
        "messages": messages,
        "gold_actions": [{"name": a.tool, "args": a.args} for a in task.expected_actions],
        "required_outputs": task.required_outputs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", default="hosted_vllm/banglatau-teacher")
    parser.add_argument("--user", default="hosted_vllm/banglatau-simulator")
    parser.add_argument(
        "--domains", default="mfs,fcommerce,bank,telecom,utility_bill,rideshare,eticket"
    )
    parser.add_argument("--conditions", default="C0,C1,C2,C3")
    parser.add_argument("--samples", type=int, default=4)
    parser.add_argument(
        "--max-episodes",
        type=int,
        default=2000,
        help="hard cap on episodes (local compute budget, not USD)",
    )
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--max-steps", type=int, default=30)
    parser.add_argument("--min-compliance", type=float, default=0.90)
    parser.add_argument("--limit-tasks", type=int, default=None)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache-dir", type=Path, default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="use mock agent + mock simulator; no model server needed",
    )
    args = parser.parse_args(argv)

    if not args.dry_run:
        _assert_local(args.agent, "--agent")
        _assert_local(args.user, "--user")
        if args.agent == args.user:
            raise SystemExit("[reject] teacher and simulator must be different models")
    if args.samples < 1 or args.max_episodes < 1:
        raise SystemExit("[reject] --samples and --max-episodes must be positive")

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    accepted_path = out_dir / "accepted.jsonl"
    failed_path = out_dir / "failed.jsonl"
    progress_path = out_dir / "progress.jsonl"
    cache_dir = args.cache_dir or (out_dir / "cache")
    cache = ResponseCache(cache_dir)
    done = rl.read_done_keys(progress_path)

    domain_names = [d.strip() for d in args.domains.split(",") if d.strip()]
    condition_ids = [c.strip() for c in args.conditions.split(",") if c.strip()]
    loaded = _load_tasks(domain_names, args.limit_tasks)
    task_ids = [(name, task.id) for name, _, task in loaded]
    plan = rl.build_plan(task_ids, condition_ids, args.samples, max_episodes=args.max_episodes)
    task_by_id = {task.id: (name, domain, task) for name, domain, task in loaded}

    agent_spec = "mock/perfect" if args.dry_run else args.agent
    simulator_spec = "mock/user" if args.dry_run else args.user
    agents: dict[tuple[str, str], Any] = {}
    simulators: dict[str, Any] = {}
    counts = {"accepted": 0, "failed": 0, "skipped": 0, "total": len(plan)}

    for item in plan:
        if item.key in done:
            counts["skipped"] += 1
            continue
        _, domain, task = task_by_id[item.task_id]
        condition = get_condition(item.condition)
        agent_key = (item.domain, item.condition)
        if agent_key not in agents:
            agents[agent_key] = make_agent(agent_spec, domain, condition, cache=cache)
        if item.condition not in simulators:
            simulators[item.condition] = make_simulator(simulator_spec, cache=cache)
        agent = agents[agent_key]
        simulator = simulators[item.condition]
        _set_trial_context(agent, item.sample_index, task.id)
        _set_trial_context(simulator, item.sample_index, task.id)
        episode = run_episode(task, domain, agent, simulator, condition, max_steps=args.max_steps)
        score = score_episode(task, episode)
        expected_script = episode.expected_script or _profile_for(task, condition).script
        compliance = rl.episode_compliance(condition.id, episode)
        accepted, labels = rl.evaluate(
            episode,
            score,
            condition_id=condition.id,
            expected_script=expected_script,
            expected_form=task.user.address_form,
            min_compliance=args.min_compliance,
        )
        row = _row(item, task, episode, score, accepted, labels, compliance, condition, domain)
        if accepted:
            rl.append_jsonl(accepted_path, [row])
            counts["accepted"] += 1
        else:
            rl.append_jsonl(failed_path, [row])
            counts["failed"] += 1
        rl.append_jsonl(progress_path, [{"key": item.key, "accepted": accepted}])
        done.add(item.key)
        if (counts["accepted"] + counts["failed"]) % 25 == 0:
            print(json.dumps({"progress": counts}, ensure_ascii=False), flush=True)

    print(json.dumps({"done": True, "counts": counts}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
