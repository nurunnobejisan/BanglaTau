"""Episode runner: wire a user simulator to an agent over a domain database.

The runner is deliberately small and deterministic:

* tools are executed against a fresh copy of ``db.json``;
* the conversation is capped at ``max_steps`` agent turns;
* every tool error is fed back to the agent as text (never raised);
* the result JSON records model ids, condition, seed, prompt hashes and cost.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from banglatau import __version__
from banglatau.agent import (
    AgentReply,
    CachedChatModel,
    ChatModel,
    DailyQuotaExhausted,
    EmptyReasoningContentError,
    LiteLLMModel,
    MockAgent,
    NativeToolAgent,
    RateLimitExhausted,
    ReActAgent,
    ResponseCache,
    ServerError,
    is_ollama_model,
    ollama_model_digest,
)
from banglatau.cmi import compute_cmi
from banglatau.conditions import Condition, get_condition
from banglatau.domain_api import ToolError, ToolSpec
from banglatau.domains import Domain, list_domains, load_domain
from banglatau.hashing import db_hash
from banglatau.metrics import aggregate
from banglatau.normalizer import normalize_banglish_text
from banglatau.realism import RealismProfile, detect_script
from banglatau.realism.engine import BanglaRealismEngine
from banglatau.schema import Task
from banglatau.scoring import Episode, ScoreResult, ToolCall, score_episode
from banglatau.simulator import DONE_TOKEN, LLMUserSimulator, MockUserSimulator

__all__ = [
    "BudgetExceeded",
    "BudgetGuard",
    "LLMAgentAdapter",
    "RunConfig",
    "is_mock_agent",
    "is_mock_simulator",
    "make_agent",
    "make_simulator",
    "run_episode",
    "run_experiment",
    "run_trials",
]


class BudgetExceeded(RuntimeError):
    """Raised when a run would exceed BANGLATAU_BUDGET_USD."""


@dataclass
class BudgetGuard:
    limit_usd: float
    spent_usd: float = 0.0
    # Lock makes charges atomic when cells/tasks run on concurrent workers.
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def charge(self, amount: float) -> None:
        with self._lock:
            self.spent_usd += amount
            spent = self.spent_usd
            exceeded = self.limit_usd >= 0 and spent > self.limit_usd
        if exceeded:
            raise BudgetExceeded(
                f"budget exceeded: spent ${spent:.4f} of ${self.limit_usd:.2f}"
            )

    @classmethod
    def from_env(cls, default: float = 5.0) -> BudgetGuard:
        raw = os.environ.get("BANGLATAU_BUDGET_USD")
        return cls(limit_usd=float(raw) if raw else default)


class AgentLike(Protocol):
    def reset(self, task: Task) -> None: ...
    def act(self, history: list[dict[str, str]]) -> AgentReply: ...


class SimulatorLike(Protocol):
    def reset(self, task: Task, profile: RealismProfile) -> None: ...
    def respond(self, history: list[dict[str, str]]) -> str: ...


# Mock specs are deterministic helpers, never leaderboard-eligible runs.
MOCK_AGENT_SPECS = frozenset({"mock/perfect", "mock", "perfect", "mock/lazy", "lazy"})
MOCK_SIMULATOR_SPECS = frozenset({"mock/user", "mock", "user"})


def is_mock_agent(spec: str) -> bool:
    return spec in MOCK_AGENT_SPECS


def is_mock_simulator(spec: str) -> bool:
    return spec in MOCK_SIMULATOR_SPECS


@dataclass
class LLMAgentAdapter:
    """Adapt a ChatModel + strategy to the simple ``act(history)`` interface."""

    model: ChatModel
    strategy: str = "native"
    condition: Condition | None = None
    domain: Domain | None = None
    max_steps: int = 30
    _task: Task | None = None
    _history: list[dict[str, str]] = field(default_factory=list)

    def reset(self, task: Task) -> None:
        self._task = task
        self._history = []

    def act(self, history: list[dict[str, str]]) -> AgentReply:
        assert self.domain is not None and self.condition is not None
        cond = self.condition
        policy = self.domain.policy_bn if cond.policy_lang == "bn" else self.domain.policy_en
        tools = self.domain.tools
        if self.strategy == "react":
            impl: ReActAgent | NativeToolAgent = ReActAgent(model=self.model)
            system = impl.system_prompt(self.domain.name, policy, tools)
            return impl.act(history, system, tools, lang=cond.tool_desc_lang)
        impl = NativeToolAgent(model=self.model)
        system = impl.system_prompt(self.domain.name, policy, tools)
        return impl.act(history, system, tools, lang=cond.tool_desc_lang)


def make_agent(
    spec: str,
    domain: Domain,
    condition: Condition,
    *,
    cache: ResponseCache | None = None,
    max_total_wait_s: float | None = None,
) -> AgentLike:
    """Build an agent from a CLI spec: ``mock/perfect`` or ``<provider>/<model>``."""
    if spec in {"mock/lazy", "lazy"}:
        return MockAgent(mode="lazy", language=condition.user_dialogue)
    if is_mock_agent(spec):
        return MockAgent(mode="perfect", language=condition.user_dialogue)
    strategy = "native"
    if spec.startswith("react:"):
        strategy = "react"
        spec = spec[len("react:") :]
    model = LiteLLMModel(spec, max_total_wait_s=max_total_wait_s)
    return LLMAgentAdapter(
        model=CachedChatModel(model, cache=cache),
        strategy=strategy,
        condition=condition,
        domain=domain,
    )


def make_simulator(
    spec: str,
    engine: BanglaRealismEngine | None = None,
    *,
    cache: ResponseCache | None = None,
    max_total_wait_s: float | None = None,
) -> SimulatorLike:
    engine = engine or BanglaRealismEngine()
    if is_mock_simulator(spec):
        return MockUserSimulator(engine=engine)
    return LLMUserSimulator(
        model=CachedChatModel(LiteLLMModel(spec, max_total_wait_s=max_total_wait_s), cache=cache),
        engine=engine,
    )


def _profile_for(task: Task, condition: Condition) -> RealismProfile:
    script: str = task.user.script
    if condition.id == "C0":
        script = "english"
    elif condition.id == "C2":
        script = "banglish"
    elif condition.id in {"C1", "C3"} and script == "banglish":
        script = "bangla"
    noise = condition.bn_user_noise or task.user.noise
    return RealismProfile(
        script=script,
        address_form=task.user.address_form,
        noise=noise,
        seed=task.id,
    )


def _execute(
    domain: Domain,
    db: dict[str, Any],
    call: dict[str, Any],
    log: list[ToolCall],
) -> str:
    name = call.get("name", "")
    args = call.get("args", {}) or {}
    spec: ToolSpec | None = domain.tools.get(name)
    if spec is None:
        log.append(ToolCall(name=name, args=args, error="unknown tool"))
        return f"Error: unknown tool {name!r}"
    try:
        parsed = spec.args_model.model_validate(args)
        result = spec.fn(db, parsed)
    except ToolError as exc:
        log.append(ToolCall(name=name, args=args, error=str(exc)))
        return f"Error: {exc}"
    except Exception as exc:  # validation or tool crash — tell the agent
        log.append(ToolCall(name=name, args=args, error=str(exc)))
        return f"Error: {exc}"
    log.append(ToolCall(name=name, args=args, result=result))
    return json.dumps(result, ensure_ascii=False)


def _set_trial_context(obj: object, trial_index: int, namespace: str) -> None:
    model = getattr(obj, "model", None)
    if model is not None and hasattr(model, "set_trial"):
        model.set_trial(trial_index, namespace=namespace)


def _charge_model_cost(obj: object, budget: BudgetGuard | None, prev_spent: float) -> float:
    if budget is None:
        return prev_spent
    model = getattr(obj, "model", None)
    inner = getattr(model, "inner", model)
    total = float(getattr(inner, "total_cost_usd", 0.0) or 0.0)
    delta = max(0.0, total - prev_spent)
    if delta > 0.0:
        budget.charge(delta)
    return total


def _agent_view(transcript: list[dict[str, Any]], normalize_banglish: bool) -> list[dict[str, Any]]:
    if not normalize_banglish:
        return transcript
    return [
        {**m, "content": normalize_banglish_text(str(m.get("content") or ""))}
        if m.get("role") == "user"
        else m
        for m in transcript
    ]


def run_episode(
    task: Task,
    domain: Domain,
    agent: AgentLike,
    simulator: SimulatorLike,
    condition: Condition,
    max_steps: int = 30,
    budget: BudgetGuard | None = None,
    *,
    normalize_banglish: bool = False,
) -> Episode:
    """Run one conversation and return the resulting episode."""
    profile = _profile_for(task, condition)
    db = domain.fresh_db()
    transcript: list[dict[str, Any]] = []
    tool_log: list[ToolCall] = []

    agent.reset(task)
    simulator.reset(task, profile)

    agent_cost_seen = float(getattr(getattr(getattr(agent, "model", None), "inner", getattr(agent, "model", None)), "total_cost_usd", 0.0) or 0.0)
    sim_cost_seen = float(getattr(getattr(getattr(simulator, "model", None), "inner", getattr(simulator, "model", None)), "total_cost_usd", 0.0) or 0.0)

    try:
        user_message = simulator.respond(transcript)
    except (RateLimitExhausted, ServerError, EmptyReasoningContentError):
        return Episode(
            task=task,
            transcript=transcript,
            tool_calls=tool_log,
            final_db=db,
            expected_script=profile.script,
            infra_error=True,
        )
    sim_cost_seen = _charge_model_cost(simulator, budget, sim_cost_seen)
    consecutive_empty_user = 0 if user_message.strip() else 1
    transcript.append({"role": "user", "content": user_message})
    if DONE_TOKEN in user_message:
        return Episode(
            task=task,
            transcript=transcript,
            tool_calls=tool_log,
            final_db=db,
            expected_script=profile.script,
        )

    hit_step_limit = True
    tool_call_seq = 0
    for _ in range(max_steps):
        try:
            reply = agent.act(_agent_view(transcript, normalize_banglish))
        except (RateLimitExhausted, ServerError, EmptyReasoningContentError):
            return Episode(
                task=task,
                transcript=transcript,
                tool_calls=tool_log,
                final_db=db,
                expected_script=profile.script,
                infra_error=True,
            )
        agent_cost_seen = _charge_model_cost(agent, budget, agent_cost_seen)
        if reply.tool_calls:
            call_ids: list[str] = []
            formatted_calls: list[dict[str, Any]] = []
            for call in reply.tool_calls:
                call_id = str(call.get("id") or "").strip()
                if not call_id:
                    tool_call_seq += 1
                    call_id = f"call_{tool_call_seq}"
                call_ids.append(call_id)
                args_val = call.get("args", {})
                args_str = (
                    args_val
                    if isinstance(args_val, str)
                    else json.dumps(args_val, ensure_ascii=False)
                )
                formatted_calls.append(
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": call.get("name", ""),
                            "arguments": args_str,
                        },
                    }
                )
            transcript.append(
                {
                    "role": "assistant",
                    "content": reply.content or "",
                    "tool_calls": formatted_calls,
                }
            )
            for call_id, call in zip(call_ids, reply.tool_calls, strict=True):
                observation = _execute(domain, db, call, tool_log)
                transcript.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "name": call.get("name", ""),
                        "content": observation,
                    }
                )
        else:
            if reply.content:
                transcript.append({"role": "assistant", "content": reply.content})
            try:
                user_message = simulator.respond(transcript)
            except (RateLimitExhausted, ServerError, EmptyReasoningContentError):
                return Episode(
                    task=task,
                    transcript=transcript,
                    tool_calls=tool_log,
                    final_db=db,
                    expected_script=profile.script,
                    infra_error=True,
                )
            sim_cost_seen = _charge_model_cost(simulator, budget, sim_cost_seen)
            consecutive_empty_user = 0 if user_message.strip() else consecutive_empty_user + 1
            transcript.append({"role": "user", "content": user_message})
            if consecutive_empty_user >= 3:
                return Episode(
                    task=task,
                    transcript=transcript,
                    tool_calls=tool_log,
                    final_db=db,
                    expected_script=profile.script,
                    simulator_empty=True,
                    infra_error=True,
                )
            if DONE_TOKEN in user_message:
                hit_step_limit = False
                break
    return Episode(
        task=task,
        transcript=transcript,
        tool_calls=tool_log,
        final_db=db,
        expected_script=profile.script,
        hit_step_limit=hit_step_limit,
    )


def _user_turn_compliant(condition_id: str, text: str) -> bool:
    actual = detect_script(text)
    if condition_id == "C0":
        return actual == "english"
    if condition_id == "C2":
        return actual == "banglish"
    return actual in {"bangla", "mixed"}


def run_trials(
    task: Task,
    domain: Domain,
    agent: AgentLike,
    simulator: SimulatorLike,
    condition: Condition,
    trials: int,
    max_steps: int = 30,
    budget: BudgetGuard | None = None,
    episodes_out: list[tuple[int, Episode, ScoreResult]] | None = None,
    *,
    normalize_banglish: bool = False,
) -> tuple[list[ScoreResult], list[tuple[str, str, str]]]:
    """Run ``trials`` episodes of one task; return scores and fidelity triples."""
    scores: list[ScoreResult] = []
    replies: list[tuple[str, str, str]] = []
    profile = _profile_for(task, condition)
    for trial_idx in range(trials):
        _set_trial_context(agent, trial_idx, task.id)
        _set_trial_context(simulator, trial_idx, task.id)
        episode_started = time.monotonic()
        episode = run_episode(
            task, domain, agent, simulator, condition, max_steps, budget,
            normalize_banglish=normalize_banglish,
        )
        score = score_episode(task, episode)
        score.detail["duration_s"] = round(time.monotonic() - episode_started, 3)
        if episodes_out is not None:
            episodes_out.append((trial_idx, episode, score))
        user_cmis = []
        comp_flags = []
        for m in episode.transcript:
            if m["role"] == "user" and DONE_TOKEN not in m["content"]:
                cmi_stat = compute_cmi(m["content"], field="runtime.user_turn")
                user_cmis.append(cmi_stat.model_dump())
                comp_flags.append(_user_turn_compliant(condition.id, m["content"]))
        score.detail["user_turns_cmi"] = user_cmis
        score.detail["user_turns_compliant"] = comp_flags
        scores.append(score)
        replies.extend(
            (profile.script, profile.address_form, m["content"])
            for m in episode.transcript
            if m["role"] == "assistant" and m["content"]
        )
    return scores, replies


@dataclass
class RunConfig:
    domain: str
    condition: str = "C2"
    agent: str = "mock/perfect"
    user: str = "mock/user"
    trials: int = 1
    seed: int = 0
    max_steps: int = 30
    budget_usd: float = 5.0
    dry_run: bool = False
    limit: int | None = None
    cache_dir: Path | None = None
    max_total_wait_s: float | None = None
    save_transcripts: bool | None = None
    workers: int = 1
    normalize_banglish: bool = False

    def condition_obj(self) -> Condition:
        return get_condition(self.condition)


def _prompt_hash(payload: str) -> str:
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _litellm_version() -> str | None:
    try:
        return importlib.metadata.version("litellm")
    except importlib.metadata.PackageNotFoundError:
        return None


def run_experiment(
    config: RunConfig,
    out: Path | None = None,
    *,
    budget: BudgetGuard | None = None,
    cache: ResponseCache | None = None,
) -> dict[str, Any]:
    """Run a full experiment (all tasks of a domain) and return the result JSON."""
    domain = load_domain(config.domain)
    condition = config.condition_obj()
    shared_cache = cache or (ResponseCache(config.cache_dir) if config.cache_dir else None)
    agent = make_agent(
        config.agent,
        domain,
        condition,
        cache=shared_cache,
        max_total_wait_s=config.max_total_wait_s,
    )
    simulator = make_simulator(
        config.user,
        cache=shared_cache,
        max_total_wait_s=config.max_total_wait_s,
    )
    guard = budget or BudgetGuard(limit_usd=config.budget_usd)
    experiment_started = time.monotonic()

    tasks = domain.tasks[: config.limit] if config.limit is not None else domain.tasks
    existing_tasks: dict[str, list[dict[str, Any]]] = {}
    if out is not None and out.exists():
        try:
            prev = json.loads(out.read_text(encoding="utf-8"))
            if isinstance(prev, dict) and isinstance(prev.get("tasks"), dict):
                existing_tasks = prev["tasks"]
        except (OSError, json.JSONDecodeError):
            existing_tasks = {}

    should_save_transcripts = (
        config.save_transcripts if config.save_transcripts is not None else (config.limit is not None)
    )
    recorded_episodes: list[tuple[int, Episode, ScoreResult]] | None = (
        [] if should_save_transcripts else None
    )
    scores_by_task: dict[str, list[ScoreResult]] = {}
    replies: list[tuple[str, str, str]] = []
    all_compliance: list[bool] = []
    all_turn_cmis: list[float] = []

    def _absorb(scores: list[ScoreResult], task_replies: list[tuple[str, str, str]]) -> None:
        replies.extend(task_replies)
        for s in scores:
            all_compliance.extend(s.detail.get("user_turns_compliant", []))
            all_turn_cmis.extend(c["cmi"] for c in s.detail.get("user_turns_cmi", []))

    pending: list[Task] = []
    for task in tasks:
        prev_trials = existing_tasks.get(task.id)
        if prev_trials and all(
            "infra_error" not in (t.get("failure_labels") or []) for t in prev_trials
        ):
            restored = [
                ScoreResult(
                    task_id=str(t["task_id"]),
                    reward=int(t["reward"]),
                    db_match=bool(t["db_match"]),
                    outputs_ok=bool(t["outputs_ok"]),
                    forbidden_called=list(t.get("forbidden_called") or []),
                    missing_outputs=list(t.get("missing_outputs") or []),
                    failure_labels=list(t.get("failure_labels") or []),
                    detail=dict(t.get("detail") or {}),
                )
                for t in prev_trials
            ]
            scores_by_task[task.id] = restored
            _absorb(restored, [])
            continue
        pending.append(task)

    if config.workers > 1 and pending:
        # Concurrent path: one agent/simulator pair per task (they are stateful),
        # sharing the response cache and the budget guard (both thread-safe).
        episodes_lock = threading.Lock()

        def _run_one(task: Task) -> tuple[Task, list[ScoreResult], list[tuple[str, str, str]], list[tuple[int, Episode, ScoreResult]]]:
            task_agent = make_agent(
                config.agent, domain, condition,
                cache=shared_cache, max_total_wait_s=config.max_total_wait_s,
            )
            task_simulator = make_simulator(
                config.user, cache=shared_cache, max_total_wait_s=config.max_total_wait_s,
            )
            task_episodes: list[tuple[int, Episode, ScoreResult]] = []
            scores, task_replies = run_trials(
                task,
                domain,
                task_agent,
                task_simulator,
                condition,
                trials=config.trials,
                max_steps=config.max_steps,
                budget=guard,
                episodes_out=task_episodes,
                normalize_banglish=config.normalize_banglish,
            )
            if recorded_episodes is not None:
                with episodes_lock:
                    recorded_episodes.extend(task_episodes)
            return task, scores, task_replies, task_episodes

        with ThreadPoolExecutor(max_workers=config.workers) as pool:
            futures = [pool.submit(_run_one, t) for t in pending]
            for fut in as_completed(futures):
                task, scores, task_replies, _ = fut.result()
                scores_by_task[task.id] = scores
                _absorb(scores, task_replies)
    else:
        for task in pending:
            scores, task_replies = run_trials(
                task,
                domain,
                agent,
                simulator,
                condition,
                trials=config.trials,
                max_steps=config.max_steps,
                budget=guard,
                episodes_out=recorded_episodes,
                normalize_banglish=config.normalize_banglish,
            )
            scores_by_task[task.id] = scores
            _absorb(scores, task_replies)

    agg = aggregate(condition.key, domain.name, scores_by_task, replies)
    compliance_rate = (
        round(sum(all_compliance) / len(all_compliance), 4) if all_compliance else 1.0
    )
    noncompliant = bool(all_compliance) and compliance_rate < 0.90
    mean_cmi = round(sum(all_turn_cmis) / len(all_turn_cmis), 2) if all_turn_cmis else 0.0
    agg_dict = agg.as_dict()
    agg_dict["simulator_compliance"] = compliance_rate
    agg_dict["simulator_noncompliant"] = noncompliant
    agg_dict["mean_runtime_cmi"] = mean_cmi

    durations = [
        s.detail["duration_s"]
        for scores in scores_by_task.values()
        for s in scores
        if isinstance(s.detail.get("duration_s"), (int, float))
    ]
    mean_episode_s = round(sum(durations) / len(durations), 2) if durations else None
    if mean_episode_s is not None:
        agg_dict["mean_episode_s"] = mean_episode_s
    total_wall_s = round(time.monotonic() - experiment_started, 2)

    from banglatau.realism.fingerprint import condition_fingerprint_sha256
    from banglatau.tasksets import _manifest_path, sha256_file

    agent_model_obj = getattr(getattr(agent, "model", None), "inner", getattr(agent, "model", None))
    agent_429 = int(getattr(agent_model_obj, "rate_limit_count", 0) or 0)
    sim_429 = int(getattr(getattr(getattr(simulator, "model", None), "inner", getattr(simulator, "model", None)), "rate_limit_count", 0) or 0)
    infra_retries = agent_429 + sim_429
    infra_errors = sum(
        1
        for scores in scores_by_task.values()
        for s in scores
        if "infra_error" in s.failure_labels
    )
    agent_model_digest = ollama_model_digest(config.agent) if is_ollama_model(config.agent) else None
    thinking_mode = getattr(agent_model_obj, "thinking_mode", None) if is_ollama_model(config.agent) else None

    mpath = _manifest_path("v2.0")
    manifest_sha = sha256_file(mpath) if mpath.exists() else None
    result = {
        "run_id": f"run-{uuid.uuid4().hex[:12]}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "taskset_version": "v2.0",
        "manifest_sha256": manifest_sha,
        "condition_fingerprint_sha256": condition_fingerprint_sha256(),
        "banglatau_version": __version__,
        "litellm_version": _litellm_version(),
        "domain": domain.name,
        "condition": condition.key,
        "condition_id": condition.id,
        "agent_model": config.agent,
        "agent_model_digest": agent_model_digest,
        "thinking_mode": thinking_mode,
        "user_model": config.user,
        "agent_temperature": getattr(agent, "temperature", 0.0),
        "user_temperature": getattr(simulator, "temperature", 0.0),
        "max_steps": config.max_steps,
        "seed": config.seed,
        "trials": config.trials,
        # Mock specs are deterministic scaffolding; marking them here keeps
        # collect_results() from promoting a perfect mock score to the
        # verified leaderboard.
        "dry_run": config.dry_run or is_mock_agent(config.agent) or is_mock_simulator(config.user),
        "simulator_compliance": compliance_rate,
        "simulator_noncompliant": noncompliant,
        "mean_runtime_cmi": mean_cmi,
        "infra_retries": infra_retries,
        "infra_errors": infra_errors,
        "rate_limit_429_count": infra_retries,
        "infra_error_count": infra_errors,
        "prompt_hashes": {
            "policy_en": _prompt_hash(domain.policy_en),
            "policy_bn": _prompt_hash(domain.policy_bn),
            "tools": _prompt_hash(json.dumps(sorted(domain.tools), ensure_ascii=False)),
        },
        "cost_usd": round(guard.spent_usd, 6),
        "duration_s": total_wall_s,
        "workers": config.workers,
        "normalize_banglish": config.normalize_banglish,
        "aggregate": agg_dict,
        "tasks": {
            task_id: [s.as_dict() for s in scores]
            for task_id, scores in scores_by_task.items()
        },
    }
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if recorded_episodes is not None:
        if out is not None:
            transcripts_path = out.with_suffix(".transcripts.jsonl")
        else:
            from banglatau.paths import results_dir

            transcripts_path = results_dir() / f"{result['run_id']}.transcripts.jsonl"
        transcripts_path.parent.mkdir(parents=True, exist_ok=True)
        ordered_episodes = sorted(
            recorded_episodes, key=lambda t: (t[1].task.id, t[0])
        )
        lines = [
            json.dumps(
                {
                    "task_id": ep.task.id,
                    "trial": trial_idx,
                    "reward": sc.reward,
                    "failure_labels": sc.failure_labels,
                    "infra_error": ep.infra_error,
                    "normalize_banglish": config.normalize_banglish,
                    "final_db_hash": db_hash(ep.final_db),
                    "duration_s": sc.detail.get("duration_s"),
                    "transcript": ep.transcript,
                    "tool_log": [
                        {
                            "name": tc.name,
                            "args": tc.args,
                            "result": tc.result,
                            "error": tc.error,
                        }
                        for tc in ep.tool_calls
                    ],
                },
                ensure_ascii=False,
            )
            for trial_idx, ep, sc in ordered_episodes
        ]
        transcripts_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        result["transcripts_file"] = str(transcripts_path)
    return result


def run_suite(
    *,
    agent: str,
    user: str,
    trials: int = 1,
    domains: list[str] | None = None,
    conditions: list[str] | None = None,
    budget_usd: float = 5.0,
    out_dir: Path,
    cache_dir: Path | None = None,
    max_steps: int = 30,
    seed: int = 0,
    dry_run: bool = False,
    limit: int | None = None,
    max_total_wait_s: float | None = None,
    workers: int = 1,
    normalize_banglish: bool = False,
) -> dict[str, Any]:
    """Run ``domains × conditions`` sequentially with a shared BudgetGuard and resume support.

    ``workers`` fans out *tasks within each cell* across a thread pool; cells
    themselves stay sequential so budget trips and quota aborts stay orderly.
    """
    dom_list = domains or list_domains()
    cond_list = [get_condition(c).id for c in (conditions or ["C0", "C1", "C2", "C3"])]
    out_dir.mkdir(parents=True, exist_ok=True)
    shared_budget = BudgetGuard(limit_usd=budget_usd)
    shared_cache = ResponseCache(cache_dir) if cache_dir is not None else None

    completed: list[str] = []
    skipped: list[str] = []
    failed: list[dict[str, str]] = []
    aborted_budget = False
    aborted_daily = False

    for dom_name in dom_list:
        for cond_id in cond_list:
            cell_file = out_dir / f"{dom_name}_{cond_id}.json"
            if cell_file.exists():
                try:
                    prev = json.loads(cell_file.read_text(encoding="utf-8"))
                    prev_infra = int(prev.get("infra_errors", prev.get("infra_error_count", 0)) or 0)
                except (OSError, json.JSONDecodeError, TypeError, ValueError):
                    prev_infra = 1
                if prev_infra == 0:
                    skipped.append(str(cell_file))
                    continue
            cfg = RunConfig(
                domain=dom_name,
                condition=cond_id,
                agent=agent,
                user=user,
                trials=trials,
                seed=seed,
                max_steps=max_steps,
                budget_usd=budget_usd,
                dry_run=dry_run,
                limit=limit,
                cache_dir=cache_dir,
                max_total_wait_s=max_total_wait_s,
                workers=workers,
                normalize_banglish=normalize_banglish,
            )
            try:
                run_experiment(cfg, out=cell_file, budget=shared_budget, cache=shared_cache)
                completed.append(str(cell_file))
            except BudgetExceeded:
                aborted_budget = True
                break
            except DailyQuotaExhausted as exc:
                aborted_daily = True
                print(exc.resume_hint or "Daily quota exhausted; progress saved.")
                break
            except Exception as exc:
                # One broken cell (crashed server, unexpected bug) must not lose
                # the rest of the suite; resume re-runs unwritten cells.
                failed.append({"cell": str(cell_file), "error": f"{type(exc).__name__}: {exc}"})
        if aborted_budget or aborted_daily:
            break

    return {
        "out_dir": str(out_dir),
        "completed": completed,
        "skipped": skipped,
        "failed": failed,
        "aborted_on_budget": aborted_budget,
        "aborted_on_daily_quota": aborted_daily,
        "cost_usd": round(shared_budget.spent_usd, 6),
    }


def summarize_result(result: dict[str, Any]) -> dict[str, Any]:
    """A compact view for the CLI."""
    agg = result["aggregate"]
    return {
        "domain": agg["domain"],
        "condition": agg["condition"],
        "n_tasks": agg["n_tasks"],
        "pass_hat": agg["pass_hat"],
        "mean_reward": agg["mean_reward"],
        "fidelity": agg["fidelity"],
        "failures": agg["failures"],
        "cost_usd": result["cost_usd"],
        "mean_episode_s": agg.get("mean_episode_s"),
    }
