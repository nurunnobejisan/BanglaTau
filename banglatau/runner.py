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
import subprocess
import time
import uuid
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
    LiteLLMModel,
    MockAgent,
    NativeToolAgent,
    RateLimitExhausted,
    ReActAgent,
    ResponseCache,
    is_ollama_model,
    ollama_model_digest,
)
from banglatau.cmi import compute_cmi
from banglatau.conditions import Condition, get_condition
from banglatau.defaults import DEFAULT_BUDGET_USD, DEFAULT_USER_MODEL
from banglatau.domain_api import ToolError, ToolSpec
from banglatau.domains import Domain, list_domains, load_domain
from banglatau.kb import build_c9_rag_policy_prompt
from banglatau.metrics import aggregate
from banglatau.realism import RealismProfile, detect_script
from banglatau.realism.engine import BanglaRealismEngine
from banglatau.realism.surface import apply_asr_noise_bn, apply_heavy_code_switch
from banglatau.sandbox import host_execution_allowed, in_container, sandbox_mode
from banglatau.schema import Task
from banglatau.scoring import Episode, ScoreResult, ToolCall, is_quarantined_trial, score_episode
from banglatau.simulator import (
    DONE_TOKEN,
    LLMUserSimulator,
    MockUserSimulator,
    simulator_fact_violations,
)

__all__ = [
    "BudgetExceeded",
    "BudgetGuard",
    "LLMAgentAdapter",
    "RunConfig",
    "budget_limit_from_env",
    "is_mock_agent",
    "is_mock_simulator",
    "make_agent",
    "make_simulator",
    "resolve_budget_limit",
    "run_episode",
    "run_experiment",
    "run_trials",
]


class BudgetExceeded(RuntimeError):
    """Raised when a run would exceed BANGLATAU_BUDGET_USD."""


def budget_limit_from_env() -> float | None:
    """Read ``BANGLATAU_BUDGET_USD``; return ``None`` when unset or blank."""
    raw = os.environ.get("BANGLATAU_BUDGET_USD")
    if raw is None or not raw.strip():
        return None
    return float(raw)


def resolve_budget_limit(explicit: float | None) -> float:
    """Resolve a budget guard limit: explicit flag, then env, then default."""
    if explicit is not None:
        return float(explicit)
    env_limit = budget_limit_from_env()
    return DEFAULT_BUDGET_USD if env_limit is None else env_limit


@dataclass
class BudgetGuard:
    limit_usd: float
    spent_usd: float = 0.0

    def charge(self, amount: float) -> None:
        self.spent_usd += amount
        if self.limit_usd >= 0 and self.spent_usd > self.limit_usd:
            raise BudgetExceeded(
                f"budget exceeded: spent ${self.spent_usd:.4f} of ${self.limit_usd:.2f}"
            )

    @classmethod
    def from_env(cls, default: float = DEFAULT_BUDGET_USD) -> BudgetGuard:
        raw = budget_limit_from_env()
        return cls(limit_usd=default if raw is None else raw)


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


def resolve_user_model(config: RunConfig) -> tuple[str, str]:
    """Resolve the simulator model and record where the choice came from.

    Explicit ``--user`` always wins. Mock/dry runs use the deterministic mock.
    Real runs use the pinned reference simulator so the default is never an
    accidental ``mock/user`` run that silently looks like a real one.
    """
    if config.user:
        return config.user, "explicit"
    if config.dry_run or is_mock_agent(config.agent):
        return "mock/user", "mock_default"
    return DEFAULT_USER_MODEL, "pinned_default"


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
        if cond.policy_lang == "rag":
            as_of = self._task.as_of_date if self._task else None
            policy = build_c9_rag_policy_prompt(self.domain.name, as_of_date=as_of)
        elif cond.policy_lang == "bn":
            policy = self.domain.policy_bn
        else:
            policy = self.domain.policy_en
        tools = self.domain.tools_for_condition(cond.policy_lang)
        if self._task is not None and self._task.terminal_workspace_spec:
            from banglatau.terminal_env import RUN_SHELL_SPEC

            tools = {**tools, "run_shell": RUN_SHELL_SPEC}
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
    if condition.id in {"C0", "C4"}:
        script = "english"
    elif condition.id == "C2":
        script = "banglish"
    elif condition.id == "C5":
        script = "mixed"
    elif condition.id in {"C1", "C3", "C6", "C8"} and script == "banglish":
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
    extra_tools: dict[str, ToolSpec] | None = None,
) -> str:
    name = call.get("name", "")
    args = call.get("args", {}) or {}
    spec: ToolSpec | None = (
        domain.tools.get(name)
        or domain.kb_tools.get(name)
        or (extra_tools or {}).get(name)
    )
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


def _apply_surface_mode(message: str, condition: Condition, seed: str) -> str:
    if DONE_TOKEN in message:
        return message
    if condition.surface_mode == "code_switch_heavy":
        return apply_heavy_code_switch(message, seed=seed)
    if condition.surface_mode == "asr_noisy":
        return apply_asr_noise_bn(message, seed=seed)
    return message


def _classify_infra_exc(exc: Exception) -> str:
    msg = str(exc).lower()
    if isinstance(exc, RateLimitExhausted) or "429" in msg or "rate limit" in msg:
        return "rate_limit"
    if isinstance(exc, TimeoutError) or "timeout" in msg or "timed out" in msg:
        return "infra_timeout"
    if isinstance(exc, json.JSONDecodeError) or "json" in msg or "malformed" in msg:
        return "malformed_provider_json"
    return "infra_timeout"


def run_episode(
    task: Task,
    domain: Domain,
    agent: AgentLike,
    simulator: SimulatorLike,
    condition: Condition,
    max_steps: int = 30,
    budget: BudgetGuard | None = None,
) -> Episode:
    """Run one conversation and return the resulting episode.

    Tasks carrying a ``terminal_workspace_spec`` (``C11``) get a fresh sandbox whose
    ``run_shell`` tool is mounted for the episode and cleaned up afterwards.
    """
    if not task.terminal_workspace_spec:
        return _run_episode_core(task, domain, agent, simulator, condition, max_steps, budget)
    from banglatau.terminal_env import TerminalSandbox, make_terminal_tools

    with TerminalSandbox(task.terminal_workspace_spec) as sandbox:
        return _run_episode_core(
            task,
            domain,
            agent,
            simulator,
            condition,
            max_steps,
            budget,
            extra_tools=make_terminal_tools(sandbox),
            sandbox=sandbox,
        )


def _run_episode_core(
    task: Task,
    domain: Domain,
    agent: AgentLike,
    simulator: SimulatorLike,
    condition: Condition,
    max_steps: int = 30,
    budget: BudgetGuard | None = None,
    extra_tools: dict[str, ToolSpec] | None = None,
    sandbox: Any = None,
) -> Episode:
    profile = _profile_for(task, condition)
    db = domain.fresh_db()
    transcript: list[dict[str, str]] = []
    tool_log: list[ToolCall] = []

    agent.reset(task)
    simulator.reset(task, profile)

    agent_cost_seen = float(
        getattr(
            getattr(getattr(agent, "model", None), "inner", getattr(agent, "model", None)),
            "total_cost_usd",
            0.0,
        )
        or 0.0
    )
    sim_cost_seen = float(
        getattr(
            getattr(getattr(simulator, "model", None), "inner", getattr(simulator, "model", None)),
            "total_cost_usd",
            0.0,
        )
        or 0.0
    )

    try:
        user_message = simulator.respond(transcript)
    except (RateLimitExhausted, TimeoutError, json.JSONDecodeError) as exc:
        return Episode(
            task=task,
            transcript=transcript,
            tool_calls=tool_log,
            final_db=db,
            expected_script=profile.script,
            infra_error=True,
            infra_fault_kind=_classify_infra_exc(exc),
        )
    if not user_message.strip():
        return Episode(
            task=task,
            transcript=transcript,
            tool_calls=tool_log,
            final_db=db,
            expected_script=profile.script,
            simulator_stall=True,
        )
    user_message = _apply_surface_mode(user_message, condition, f"{task.id}:0")
    sim_cost_seen = _charge_model_cost(simulator, budget, sim_cost_seen)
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
    last_call_sig: str | None = None
    repeat_error_count = 0
    for step_idx in range(max_steps):
        try:
            reply = agent.act(transcript)
        except (RateLimitExhausted, TimeoutError, json.JSONDecodeError) as exc:
            return Episode(
                task=task,
                transcript=transcript,
                tool_calls=tool_log,
                final_db=db,
                expected_script=profile.script,
                infra_error=True,
                infra_fault_kind=_classify_infra_exc(exc),
            )
        agent_cost_seen = _charge_model_cost(agent, budget, agent_cost_seen)
        if reply.content:
            transcript.append({"role": "assistant", "content": reply.content})
        for call in reply.tool_calls:
            observation = _execute(domain, db, call, tool_log, extra_tools)
            sig = json.dumps({"name": call.get("name", ""), "args": call.get("arguments", call.get("args", {}))}, sort_keys=True)
            if sig == last_call_sig and str(observation).startswith("Error:"):
                repeat_error_count += 1
                if repeat_error_count >= 2:
                    observation = (
                        f"{observation} [Hint: repeated identical failing call — "
                        "ask the user for the correct details instead of retrying.]"
                    )
            else:
                last_call_sig = sig
                repeat_error_count = 0
            transcript.append(
                {
                    "role": "tool",
                    "name": call.get("name", ""),
                    "content": observation,
                }
            )
        if repeat_error_count >= 3:
            hit_step_limit = False
            break
        if not reply.tool_calls:
            try:
                user_message = simulator.respond(transcript)
            except (RateLimitExhausted, TimeoutError, json.JSONDecodeError) as exc:
                return Episode(
                    task=task,
                    transcript=transcript,
                    tool_calls=tool_log,
                    final_db=db,
                    expected_script=profile.script,
                    infra_error=True,
                    infra_fault_kind=_classify_infra_exc(exc),
                )
            if not user_message.strip():
                return Episode(
                    task=task,
                    transcript=transcript,
                    tool_calls=tool_log,
                    final_db=db,
                    expected_script=profile.script,
                    simulator_stall=True,
                )
            user_message = _apply_surface_mode(user_message, condition, f"{task.id}:{step_idx + 1}")
            sim_cost_seen = _charge_model_cost(simulator, budget, sim_cost_seen)
            transcript.append({"role": "user", "content": user_message})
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
    if condition_id in {"C0", "C4"}:
        return actual == "english"
    if condition_id == "C2":
        return actual == "banglish"
    if condition_id == "C5":
        return actual in {"mixed", "banglish", "bangla"}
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
) -> tuple[list[ScoreResult], list[tuple[str, str, str]]]:
    """Run ``trials`` episodes of one task; return scores and fidelity triples."""
    scores: list[ScoreResult] = []
    replies: list[tuple[str, str, str]] = []
    profile = _profile_for(task, condition)
    for trial_idx in range(trials):
        _set_trial_context(agent, trial_idx, task.id)
        _set_trial_context(simulator, trial_idx, task.id)
        repair_start = len(getattr(simulator, "fact_repairs", []))
        episode = run_episode(task, domain, agent, simulator, condition, max_steps, budget)
        repairs = list(getattr(simulator, "fact_repairs", [])[repair_start:])
        score = score_episode(task, episode)
        user_cmis = []
        comp_flags = []
        fact_flags = []
        fact_violations: list[list[str]] = []
        for m in episode.transcript:
            if m["role"] == "user" and DONE_TOKEN not in m["content"]:
                cmi_stat = compute_cmi(m["content"], field="runtime.user_turn")
                user_cmis.append(cmi_stat.model_dump())
                comp_flags.append(_user_turn_compliant(condition.id, m["content"]))
                violations = simulator_fact_violations(
                    task.user.known_info, m["content"], instructions=task.user.instructions
                )
                fact_violations.append(violations)
                fact_flags.append(not violations)
        score.detail["user_turns_cmi"] = user_cmis
        score.detail["user_turns_compliant"] = comp_flags
        score.detail["user_turns_fact_violations"] = fact_violations
        score.detail["user_turns_fact_compliant"] = fact_flags
        score.detail["simulator_fact_repairs"] = repairs
        score.detail["expected_script"] = profile.script
        score.detail["expected_address_form"] = profile.address_form
        score.detail["expected_db_hash"] = task.final_db_hash
        from banglatau.hashing import db_hash

        score.detail["actual_db_hash"] = db_hash(episode.final_db)
        score.detail["transcript"] = episode.transcript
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
    user: str | None = None
    trials: int = 1
    seed: int = 0
    max_steps: int = 30
    budget_usd: float | None = None
    dry_run: bool = False
    limit: int | None = None
    task_ids: list[str] | None = None
    cache_dir: Path | None = None
    max_total_wait_s: float | None = None
    taskset_version: str = "v1.0"
    domains_root: Path | None = None

    def condition_obj(self) -> Condition:
        return get_condition(self.condition)


def _git_commit_sha() -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else None
    except (OSError, subprocess.SubprocessError):
        return None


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
    t_start = time.perf_counter()
    domain = load_domain(config.domain, root=config.domains_root)
    condition = config.condition_obj()
    shared_cache = cache or (ResponseCache(config.cache_dir) if config.cache_dir else None)
    agent = make_agent(
        config.agent,
        domain,
        condition,
        cache=shared_cache,
        max_total_wait_s=config.max_total_wait_s,
    )
    user_model, user_model_source = resolve_user_model(config)
    simulator = make_simulator(
        user_model,
        cache=shared_cache,
        max_total_wait_s=config.max_total_wait_s,
    )
    guard = budget if budget is not None else BudgetGuard(
        limit_usd=resolve_budget_limit(config.budget_usd)
    )

    tasks = list(domain.tasks)
    if config.task_ids is not None:
        if not config.task_ids:
            raise ValueError("task_ids selection is empty; refusing a zero-task run")
        wanted = set(config.task_ids)
        missing = wanted - {task.id for task in tasks}
        if missing:
            raise ValueError(
                f"task_ids not found in {config.taskset_version}/{domain.name}: "
                f"{sorted(missing)[:10]}"
            )
        tasks = [task for task in tasks if task.id in wanted]
    if config.limit is not None:
        tasks = tasks[: config.limit]
    existing_tasks: dict[str, list[dict[str, Any]]] = {}
    if out is not None and out.exists():
        try:
            prev = json.loads(out.read_text(encoding="utf-8"))
            if isinstance(prev, dict) and isinstance(prev.get("tasks"), dict):
                existing_tasks = prev["tasks"]
        except (OSError, json.JSONDecodeError):
            existing_tasks = {}

    scores_by_task: dict[str, list[ScoreResult]] = {}
    replies: list[tuple[str, str, str]] = []
    all_compliance: list[bool] = []
    all_fact_compliance: list[bool] = []
    all_fact_repairs: list[str] = []
    all_turn_cmis: list[float] = []
    for task in tasks:
        prev_trials = existing_tasks.get(task.id)
        if prev_trials and all(
            not is_quarantined_trial(t.get("failure_labels") or []) for t in prev_trials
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
            for s in restored:
                all_compliance.extend(s.detail.get("user_turns_compliant", []))
                all_fact_compliance.extend(s.detail.get("user_turns_fact_compliant", []))
                all_fact_repairs.extend(s.detail.get("simulator_fact_repairs", []))
                all_turn_cmis.extend(c["cmi"] for c in s.detail.get("user_turns_cmi", []))
            continue

        scores, task_replies = run_trials(
            task,
            domain,
            agent,
            simulator,
            condition,
            trials=config.trials,
            max_steps=config.max_steps,
            budget=guard,
        )
        scores_by_task[task.id] = scores
        replies.extend(task_replies)
        for s in scores:
            all_compliance.extend(s.detail.get("user_turns_compliant", []))
            all_fact_compliance.extend(s.detail.get("user_turns_fact_compliant", []))
            all_fact_repairs.extend(s.detail.get("simulator_fact_repairs", []))
            all_turn_cmis.extend(c["cmi"] for c in s.detail.get("user_turns_cmi", []))

    agg = aggregate(condition.key, domain.name, scores_by_task, replies)
    compliance_rate = round(sum(all_compliance) / len(all_compliance), 4) if all_compliance else 1.0
    noncompliant = bool(all_compliance) and compliance_rate < 0.90
    fact_compliance_rate = (
        round(sum(all_fact_compliance) / len(all_fact_compliance), 4)
        if all_fact_compliance
        else 1.0
    )
    fact_error_turns = sum(1 for flag in all_fact_compliance if not flag)
    mean_cmi = round(sum(all_turn_cmis) / len(all_turn_cmis), 2) if all_turn_cmis else 0.0
    agg_dict = agg.as_dict()
    agg_dict["simulator_compliance"] = compliance_rate
    agg_dict["simulator_noncompliant"] = noncompliant
    agg_dict["simulator_fact_compliance"] = fact_compliance_rate
    agg_dict["simulator_fact_error_turns"] = fact_error_turns
    agg_dict["simulator_fact_repairs"] = len(all_fact_repairs)
    agg_dict["mean_runtime_cmi"] = mean_cmi

    from banglatau.realism.fingerprint import condition_fingerprint_sha256
    from banglatau.tasksets import _manifest_path, sha256_file

    agent_model_obj = getattr(getattr(agent, "model", None), "inner", getattr(agent, "model", None))
    sim_model_obj = getattr(
        getattr(simulator, "model", None), "inner", getattr(simulator, "model", None)
    )
    agent_429 = int(getattr(agent_model_obj, "rate_limit_count", 0) or 0)
    sim_429 = int(getattr(sim_model_obj, "rate_limit_count", 0) or 0)
    infra_retries = agent_429 + sim_429
    infra_errors = sum(
        1 for scores in scores_by_task.values() for s in scores if "infra_error" in s.failure_labels
    )
    quarantined_count = sum(
        1
        for scores in scores_by_task.values()
        for s in scores
        if is_quarantined_trial(s.failure_labels)
    )
    total_ep_count = sum(len(scores) for scores in scores_by_task.values())
    quarantine_rate = round(quarantined_count / total_ep_count, 4) if total_ep_count else 0.0
    agent_model_digest = (
        ollama_model_digest(config.agent) if is_ollama_model(config.agent) else None
    )
    thinking_mode = (
        getattr(agent_model_obj, "thinking_mode", None) if is_ollama_model(config.agent) else None
    )
    ollama_num_ctx = (
        int(getattr(agent_model_obj, "num_ctx", 16384)) if is_ollama_model(config.agent) else None
    )
    token_usage = {
        "agent_prompt_tokens": int(getattr(agent_model_obj, "prompt_tokens", 0) or 0),
        "agent_completion_tokens": int(getattr(agent_model_obj, "completion_tokens", 0) or 0),
        "sim_prompt_tokens": int(getattr(sim_model_obj, "prompt_tokens", 0) or 0),
        "sim_completion_tokens": int(getattr(sim_model_obj, "completion_tokens", 0) or 0),
    }
    token_usage["total_tokens"] = sum(token_usage.values())
    wall_clock_s = round(time.perf_counter() - t_start, 4)

    mpath = _manifest_path(config.taskset_version)
    manifest_sha = sha256_file(mpath) if mpath.exists() else None
    result = {
        "run_id": f"run-{uuid.uuid4().hex[:12]}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit_sha": _git_commit_sha(),
        "taskset_version": config.taskset_version,
        "manifest_sha256": manifest_sha,
        "condition_fingerprint_sha256": condition_fingerprint_sha256(),
        "banglatau_version": __version__,
        "litellm_version": _litellm_version(),
        "domain": domain.name,
        "condition": condition.key,
        "condition_id": condition.id,
        "selection_task_ids": [task.id for task in tasks],
        "agent_model": config.agent,
        "agent_model_digest": agent_model_digest,
        "num_ctx": ollama_num_ctx,
        "thinking_mode": thinking_mode,
        "user_model": user_model,
        "user_model_source": user_model_source,
        "user_model_pinned": user_model == DEFAULT_USER_MODEL,
        "sandbox_mode": sandbox_mode(),
        "in_sandbox_container": in_container(),
        "host_execution_opt_in": bool(host_execution_allowed() and not in_container()),
        "agent_temperature": getattr(agent, "temperature", 0.0),
        "user_temperature": getattr(simulator, "temperature", 0.0),
        "max_steps": config.max_steps,
        "seed": config.seed,
        "trials": config.trials,
        # Mock specs are deterministic scaffolding; marking them here keeps
        # collect_results() from promoting a perfect mock score to the
        # verified leaderboard.
        "dry_run": config.dry_run or is_mock_agent(config.agent) or is_mock_simulator(user_model),
        "simulator_compliance": compliance_rate,
        "simulator_noncompliant": noncompliant,
        "simulator_fact_compliance": fact_compliance_rate,
        "simulator_fact_error_turns": fact_error_turns,
        "simulator_fact_repairs": all_fact_repairs,
        "mean_runtime_cmi": mean_cmi,
        "quarantine_rate": quarantine_rate,
        "quarantined_trials": quarantined_count,
        "infra_retries": infra_retries,
        "infra_errors": infra_errors,
        "rate_limit_429_count": infra_retries,
        "infra_error_count": infra_errors,
        "wall_clock_s": wall_clock_s,
        "token_usage": token_usage,
        "prompt_hashes": {
            "policy_en": _prompt_hash(domain.policy_en),
            "policy_bn": _prompt_hash(domain.policy_bn),
            "tools": _prompt_hash(json.dumps(sorted(domain.tools), ensure_ascii=False)),
        },
        "cost_usd": round(guard.spent_usd, 6),
        "aggregate": agg_dict,
        "tasks": {
            task_id: [s.as_dict() for s in scores] for task_id, scores in scores_by_task.items()
        },
    }
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def run_suite(
    *,
    agent: str,
    user: str,
    trials: int = 1,
    domains: list[str] | None = None,
    conditions: list[str] | None = None,
    budget_usd: float | None = None,
    out_dir: Path,
    cache_dir: Path | None = None,
    max_steps: int = 30,
    seed: int = 0,
    dry_run: bool = False,
    limit: int | None = None,
    task_ids_by_domain: dict[str, list[str]] | None = None,
    max_total_wait_s: float | None = None,
) -> dict[str, Any]:
    """Run ``domains × conditions`` sequentially with a shared BudgetGuard and resume support."""
    dom_list = domains or list_domains()
    cond_list = [get_condition(c).id for c in (conditions or ["C0", "C1", "C2", "C3"])]
    out_dir.mkdir(parents=True, exist_ok=True)
    effective_limit = resolve_budget_limit(budget_usd)
    shared_budget = BudgetGuard(limit_usd=effective_limit)
    shared_cache = ResponseCache(cache_dir) if cache_dir is not None else None

    completed: list[str] = []
    skipped: list[str] = []
    aborted_budget = False
    aborted_daily = False

    for dom_name in dom_list:
        domain_obj = load_domain(dom_name)
        all_ids = [task.id for task in domain_obj.tasks]
        ids_for_domain = (task_ids_by_domain or {}).get(dom_name)
        if ids_for_domain is not None:
            if not ids_for_domain:
                raise ValueError(
                    f"task_ids selection for {dom_name} is empty; refusing a zero-task run"
                )
            wanted = set(ids_for_domain)
            selected_ids = [task_id for task_id in all_ids if task_id in wanted]
        else:
            selected_ids = list(all_ids)
        if limit is not None:
            selected_ids = selected_ids[:limit]
        expected_user, _source = resolve_user_model(
            RunConfig(domain=dom_name, agent=agent, user=user, dry_run=dry_run)
        )
        for cond_id in cond_list:
            cell_file = out_dir / f"{dom_name}_{cond_id}.json"
            if cell_file.exists():
                prev: dict[str, Any] = {}
                try:
                    loaded = json.loads(cell_file.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        prev = loaded
                    prev_infra = int(
                        prev.get("infra_errors", prev.get("infra_error_count", 0)) or 0
                    )
                except (OSError, json.JSONDecodeError, TypeError, ValueError):
                    prev_infra = 1
                matches = (
                    prev.get("selection_task_ids") == selected_ids
                    and prev.get("agent_model") == agent
                    and prev.get("user_model") == expected_user
                    and int(prev.get("trials", 0) or 0) == trials
                    and prev.get("domain") == dom_name
                    and prev.get("condition_id") == cond_id
                )
                if prev_infra == 0 and matches:
                    skipped.append(str(cell_file))
                    continue
                if not matches:
                    # Stale/mismatched cell: remove it so run_experiment does
                    # not restore trials from the previous selection/agent.
                    # Matching cells with infra errors keep the file so
                    # run_experiment can resume completed tasks.
                    cell_file.unlink(missing_ok=True)
            cfg = RunConfig(
                domain=dom_name,
                condition=cond_id,
                agent=agent,
                user=user,
                trials=trials,
                seed=seed,
                max_steps=max_steps,
                budget_usd=effective_limit,
                dry_run=dry_run,
                limit=limit,
                task_ids=(task_ids_by_domain or {}).get(dom_name),
                cache_dir=cache_dir,
                max_total_wait_s=max_total_wait_s,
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
        if aborted_budget or aborted_daily:
            break

    return {
        "out_dir": str(out_dir),
        "completed": completed,
        "skipped": skipped,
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
    }
