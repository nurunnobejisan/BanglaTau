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
import re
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
    InfraTimeoutError,
    LiteLLMModel,
    MalformedProviderResponseError,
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
from banglatau.domain_api import ToolError, ToolSpec
from banglatau.domains import Domain, list_domains, load_domain
from banglatau.hashing import joint_state_hash
from banglatau.metrics import aggregate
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

    def charge(self, amount: float) -> None:
        self.spent_usd += amount
        if self.limit_usd >= 0 and self.spent_usd > self.limit_usd:
            raise BudgetExceeded(
                f"budget exceeded: spent ${self.spent_usd:.4f} of ${self.limit_usd:.2f}"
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
    if spec.startswith("openai-http:"):
        from banglatau.adapters import OpenAIHTTPAdapter, OpenAIHTTPChatModel

        rest = spec[len("openai-http:") :]
        model_id, _, base_url = rest.partition("@")
        chat = OpenAIHTTPChatModel(
            model_id=model_id,
            base_url=base_url or "http://127.0.0.1:11434/v1",
        )
        return OpenAIHTTPAdapter(model=chat, domain=domain, condition=condition)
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
    elif condition.id in {"C1", "C3", "C6"} and script == "banglish":
        script = "bangla"
    noise = condition.bn_user_noise or task.user.noise
    return RealismProfile(
        script=script,
        address_form=task.user.address_form,
        noise=noise,
        seed=task.id,
    )


def _execute_in_registry(
    tools: dict[str, ToolSpec],
    state: dict[str, Any],
    call: dict[str, Any],
    log: list[ToolCall],
) -> str:
    name = call.get("name", "")
    args = call.get("args", {}) or {}
    spec: ToolSpec | None = tools.get(name)
    if spec is None:
        log.append(ToolCall(name=name, args=args, error="unknown tool"))
        return f"Error: unknown tool {name!r}"
    try:
        parsed = spec.args_model.model_validate(args)
        result = spec.fn(state, parsed)
    except ToolError as exc:
        log.append(ToolCall(name=name, args=args, error=str(exc)))
        return f"Error: {exc}"
    except Exception as exc:  # validation or tool crash — tell the agent
        log.append(ToolCall(name=name, args=args, error=str(exc)))
        return f"Error: {exc}"
    log.append(ToolCall(name=name, args=args, result=result))
    return json.dumps(result, ensure_ascii=False)


def _execute(
    domain: Domain,
    db: dict[str, Any],
    call: dict[str, Any],
    log: list[ToolCall],
) -> str:
    return _execute_in_registry(domain.tools, db, call, log)


_USER_TOOL_RE = re.compile(r"\[USER_TOOL:\s*([A-Za-z0-9_]+)(?:\s+(\{.*?\}))?\s*\]")


def _parse_user_tool_calls(text: str) -> tuple[list[dict[str, Any]], str]:
    """Extract ``[USER_TOOL: name {...}]`` lines and return ``(calls, clean_text)``."""
    calls: list[dict[str, Any]] = []
    for match in _USER_TOOL_RE.finditer(text):
        name = match.group(1)
        raw_args = match.group(2)
        args: dict[str, Any] = {}
        if raw_args:
            try:
                loaded = json.loads(raw_args)
                if isinstance(loaded, dict):
                    args = loaded
            except json.JSONDecodeError:
                args = {}
        calls.append({"name": name, "args": args})
    clean = _USER_TOOL_RE.sub("", text).strip()
    return calls, clean


def _execute_user_tools(
    domain: Domain,
    user_state: dict[str, Any] | None,
    calls: list[dict[str, Any]],
    user_log: list[ToolCall],
    transcript: list[dict[str, str]],
    max_user_tools: int,
) -> int:
    """Execute parsed user-device tools, respecting ``max_user_tools`` cap."""
    executed = len(user_log)
    for call in calls:
        name = call.get("name", "")
        args = call.get("args", {}) or {}
        if user_state is None or not domain.user_tools:
            msg = f"Error: user device tools are not enabled for {domain.name}"
            user_log.append(ToolCall(name=name, args=args, error=msg))
        elif executed >= max_user_tools:
            msg = f"Error: user tool call limit ({max_user_tools}) exceeded"
            user_log.append(ToolCall(name=name, args=args, error=msg))
        else:
            msg = _execute_in_registry(domain.user_tools, user_state, call, user_log)
            executed += 1
        transcript.append({"role": "tool", "name": f"user:{name}", "content": msg})
    return executed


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


def _infra_reason_for_exc(exc: Exception) -> str:
    if isinstance(exc, RateLimitExhausted):
        return "rate_limit"
    if isinstance(exc, (InfraTimeoutError, TimeoutError)):
        return "infra_timeout"
    if isinstance(exc, MalformedProviderResponseError):
        return "malformed_provider_json"
    return "infra_error"


def _infra_episode(
    task: Task,
    transcript: list[dict[str, str]],
    tool_log: list[ToolCall],
    db: dict[str, Any],
    expected_script: str,
    reason: str,
    user_tool_log: list[ToolCall] | None = None,
    user_state: dict[str, Any] | None = None,
) -> Episode:
    return Episode(
        task=task,
        transcript=transcript,
        tool_calls=tool_log,
        final_db=db,
        user_tool_calls=list(user_tool_log or []),
        final_user_state=user_state,
        expected_script=expected_script,
        infra_error=True,
        infra_reason=reason,
    )


def run_episode(
    task: Task,
    domain: Domain,
    agent: AgentLike,
    simulator: SimulatorLike,
    condition: Condition,
    max_steps: int = 30,
    budget: BudgetGuard | None = None,
    max_user_tools: int = 12,
) -> Episode:
    """Run one conversation and return the resulting episode."""
    profile = _profile_for(task, condition)
    db = domain.fresh_db()
    is_dual = (
        task.dual_control
        or bool(task.expected_user_actions)
        or task.user_device_state is not None
    )
    user_state = domain.fresh_user_state(task.user_device_state) if is_dual else None
    transcript: list[dict[str, str]] = []
    tool_log: list[ToolCall] = []
    user_tool_log: list[ToolCall] = []

    agent.reset(task)
    if is_dual and hasattr(simulator, "user_tools"):
        simulator.user_tools = domain.user_tools
    simulator.reset(task, profile)

    vision_skipped = False
    if task.attachments:
        model_id = str(getattr(getattr(agent, "model", None), "model_id", "")).lower()
        supports_vision = bool(
            getattr(agent, "supports_vision", False)
            or isinstance(agent, MockAgent)
            or any(tag in model_id for tag in ("vl", "vision", "llava", "4o", "gemini", "claude-3"))
        )
        if not supports_vision:
            vision_skipped = True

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
    except (RateLimitExhausted, InfraTimeoutError, MalformedProviderResponseError, TimeoutError) as exc:
        return _infra_episode(
            task,
            transcript,
            tool_log,
            db,
            profile.script,
            _infra_reason_for_exc(exc),
            user_tool_log=user_tool_log,
            user_state=user_state,
        )
    sim_cost_seen = _charge_model_cost(simulator, budget, sim_cost_seen)
    if not user_message.strip():
        return _infra_episode(
            task,
            transcript,
            tool_log,
            db,
            profile.script,
            "simulator_stall",
            user_tool_log=user_tool_log,
            user_state=user_state,
        )
    transcript.append({"role": "user", "content": user_message})
    if DONE_TOKEN in user_message:
        return Episode(
            task=task,
            transcript=transcript,
            tool_calls=tool_log,
            final_db=db,
            user_tool_calls=user_tool_log,
            final_user_state=user_state,
            expected_script=profile.script,
        )

    last_user_messages = [user_message.strip()]
    hit_step_limit = True
    for _ in range(max_steps):
        try:
            reply = agent.act(transcript)
        except (RateLimitExhausted, InfraTimeoutError, MalformedProviderResponseError, TimeoutError) as exc:
            return _infra_episode(
                task,
                transcript,
                tool_log,
                db,
                profile.script,
                _infra_reason_for_exc(exc),
                user_tool_log=user_tool_log,
                user_state=user_state,
            )
        agent_cost_seen = _charge_model_cost(agent, budget, agent_cost_seen)
        if reply.content:
            transcript.append({"role": "assistant", "content": reply.content})
        for call in reply.tool_calls:
            observation = _execute(domain, db, call, tool_log)
            transcript.append(
                {
                    "role": "tool",
                    "name": call.get("name", ""),
                    "content": observation,
                }
            )
        if not reply.tool_calls:
            for _ut_round in range(4):
                try:
                    user_message = simulator.respond(transcript)
                except (
                    RateLimitExhausted,
                    InfraTimeoutError,
                    MalformedProviderResponseError,
                    TimeoutError,
                ) as exc:
                    return _infra_episode(
                        task,
                        transcript,
                        tool_log,
                        db,
                        profile.script,
                        _infra_reason_for_exc(exc),
                        user_tool_log=user_tool_log,
                        user_state=user_state,
                    )
                sim_cost_seen = _charge_model_cost(simulator, budget, sim_cost_seen)
                stripped_msg = user_message.strip()
                if not stripped_msg:
                    return _infra_episode(
                        task,
                        transcript,
                        tool_log,
                        db,
                        profile.script,
                        "simulator_stall",
                        user_tool_log=user_tool_log,
                        user_state=user_state,
                    )
                user_calls, clean_user_text = _parse_user_tool_calls(user_message)
                if user_calls:
                    if clean_user_text:
                        transcript.append({"role": "user", "content": clean_user_text})
                    else:
                        transcript.append({"role": "user", "content": user_message})
                    prev_count = len(user_tool_log)
                    executed_after = _execute_user_tools(
                        domain, user_state, user_calls, user_tool_log, transcript, max_user_tools
                    )
                    if executed_after >= max_user_tools and prev_count >= max_user_tools:
                        break
                    if DONE_TOKEN in user_message:
                        hit_step_limit = False
                        break
                    continue
                transcript.append({"role": "user", "content": user_message})
                if DONE_TOKEN in user_message:
                    hit_step_limit = False
                    break
                last_user_messages.append(stripped_msg)
                if len(last_user_messages) >= 3 and len(set(last_user_messages[-3:])) == 1:
                    return _infra_episode(
                        task,
                        transcript,
                        tool_log,
                        db,
                        profile.script,
                        "simulator_stall",
                        user_tool_log=user_tool_log,
                        user_state=user_state,
                    )
                break
            if not hit_step_limit:
                break
    return Episode(
        task=task,
        transcript=transcript,
        tool_calls=tool_log,
        final_db=db,
        user_tool_calls=user_tool_log,
        final_user_state=user_state,
        vision_skipped=vision_skipped,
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
        episode = run_episode(task, domain, agent, simulator, condition, max_steps, budget)
        score = score_episode(task, episode)
        user_cmis = []
        comp_flags = []
        for m in episode.transcript:
            if m["role"] == "user" and DONE_TOKEN not in m["content"]:
                _, natural_text = _parse_user_tool_calls(m["content"])
                if not natural_text:
                    continue
                cmi_stat = compute_cmi(natural_text, field="runtime.user_turn")
                user_cmis.append(cmi_stat.model_dump())
                comp_flags.append(_user_turn_compliant(condition.id, natural_text))
        score.detail["user_turns_cmi"] = user_cmis
        score.detail["user_turns_compliant"] = comp_flags
        score.detail["transcript"] = list(episode.transcript)
        score.detail["final_db_hash"] = (
            (score.db_match and task.final_db_hash)
            or joint_state_hash(episode.final_db, episode.final_user_state)
        )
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

    def condition_obj(self) -> Condition:
        return get_condition(self.condition)


def _prompt_hash(payload: str) -> str:
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _litellm_version() -> str | None:
    try:
        return importlib.metadata.version("litellm")
    except importlib.metadata.PackageNotFoundError:
        return None


def _git_commit_sha() -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if proc.returncode == 0:
            sha = proc.stdout.strip()
            return sha or None
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def _model_usage(obj: object) -> dict[str, int]:
    model = getattr(obj, "model", None)
    inner = getattr(model, "inner", model)
    return {
        "prompt_tokens": int(getattr(inner, "prompt_tokens", 0) or 0),
        "completion_tokens": int(getattr(inner, "completion_tokens", 0) or 0),
        "total_tokens": int(getattr(inner, "total_tokens", 0) or 0),
    }


def run_experiment(
    config: RunConfig,
    out: Path | None = None,
    *,
    budget: BudgetGuard | None = None,
    cache: ResponseCache | None = None,
) -> dict[str, Any]:
    """Run a full experiment (all tasks of a domain) and return the result JSON."""
    t_start = time.monotonic()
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

    tasks = domain.tasks[: config.limit] if config.limit is not None else domain.tasks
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
    all_turn_cmis: list[float] = []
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
            for s in restored:
                all_compliance.extend(s.detail.get("user_turns_compliant", []))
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
            all_turn_cmis.extend(c["cmi"] for c in s.detail.get("user_turns_cmi", []))

    agg = aggregate(condition.key, domain.name, scores_by_task, replies)
    compliance_rate = round(sum(all_compliance) / len(all_compliance), 4) if all_compliance else 1.0
    noncompliant = bool(all_compliance) and compliance_rate < 0.90
    mean_cmi = round(sum(all_turn_cmis) / len(all_turn_cmis), 2) if all_turn_cmis else 0.0
    agg_dict = agg.as_dict()
    agg_dict["simulator_compliance"] = compliance_rate
    agg_dict["simulator_noncompliant"] = noncompliant
    agg_dict["mean_runtime_cmi"] = mean_cmi

    from banglatau.realism.fingerprint import condition_fingerprint_sha256
    from banglatau.tasksets import _manifest_path, sha256_file

    agent_model_obj = getattr(getattr(agent, "model", None), "inner", getattr(agent, "model", None))
    agent_429 = int(getattr(agent_model_obj, "rate_limit_count", 0) or 0)
    sim_429 = int(
        getattr(
            getattr(getattr(simulator, "model", None), "inner", getattr(simulator, "model", None)),
            "rate_limit_count",
            0,
        )
        or 0
    )
    infra_retries = agent_429 + sim_429
    infra_errors = sum(
        1 for scores in scores_by_task.values() for s in scores if "infra_error" in s.failure_labels
    )
    agent_model_digest = (
        ollama_model_digest(config.agent) if is_ollama_model(config.agent) else None
    )
    thinking_mode = (
        getattr(agent_model_obj, "thinking_mode", None) if is_ollama_model(config.agent) else None
    )
    num_ctx = getattr(agent_model_obj, "num_ctx", None) if agent_model_obj is not None else None
    agent_usage = _model_usage(agent)
    sim_usage = _model_usage(simulator)
    usage = {
        "prompt_tokens": agent_usage["prompt_tokens"] + sim_usage["prompt_tokens"],
        "completion_tokens": agent_usage["completion_tokens"] + sim_usage["completion_tokens"],
        "total_tokens": agent_usage["total_tokens"] + sim_usage["total_tokens"],
        "agent": agent_usage,
        "simulator": sim_usage,
    }
    wall_clock_s = round(max(0.0, time.monotonic() - t_start), 3)

    root_str = str(domain.root.resolve()) if hasattr(domain, "root") else ""
    if "v4.0-vision" in root_str:
        taskset_ver = "v4.0-vision"
    elif "v4.0-voice" in root_str:
        taskset_ver = "v4.0-voice"
    elif "v4.0-chrono" in root_str:
        taskset_ver = "v4.0-chrono"
    elif "v4.0-org" in root_str:
        taskset_ver = "v4.0-org"
    elif "v3.0-safe" in root_str:
        taskset_ver = "v3.0-safe"
    elif "v3.0" in root_str:
        taskset_ver = "v3.0"
    elif "v2.0" in root_str:
        taskset_ver = "v2.0"
    else:
        taskset_ver = "v1.0"
    mpath = _manifest_path(taskset_ver)
    manifest_sha = sha256_file(mpath) if mpath.exists() else None
    result = {
        "run_id": f"run-{uuid.uuid4().hex[:12]}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit_sha": _git_commit_sha(),
        "taskset_version": taskset_ver,
        "manifest_sha256": manifest_sha,
        "condition_fingerprint_sha256": condition_fingerprint_sha256(),
        "banglatau_version": __version__,
        "litellm_version": _litellm_version(),
        "domain": domain.name,
        "condition": condition.key,
        "condition_id": condition.id,
        "agent_model": config.agent,
        "agent_model_digest": agent_model_digest,
        "num_ctx": num_ctx,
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
        "quarantined_episodes": agg.quarantined_episodes,
        "quarantine_rate": agg.quarantine_rate,
        "quarantine_reasons": dict(agg.quarantine_reasons),
        "wall_clock_s": wall_clock_s,
        "usage": usage,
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
    budget_usd: float = 5.0,
    out_dir: Path,
    cache_dir: Path | None = None,
    max_steps: int = 30,
    seed: int = 0,
    dry_run: bool = False,
    limit: int | None = None,
    max_total_wait_s: float | None = None,
) -> dict[str, Any]:
    """Run ``domains × conditions`` sequentially with a shared BudgetGuard and resume support."""
    dom_list = domains or list_domains()
    cond_list = [get_condition(c).id for c in (conditions or ["C0", "C1", "C2", "C3"])]
    out_dir.mkdir(parents=True, exist_ok=True)
    shared_budget = BudgetGuard(limit_usd=budget_usd)
    shared_cache = ResponseCache(cache_dir) if cache_dir is not None else None

    completed: list[str] = []
    skipped: list[str] = []
    aborted_budget = False
    aborted_daily = False

    for dom_name in dom_list:
        for cond_id in cond_list:
            cell_file = out_dir / f"{dom_name}_{cond_id}.json"
            if cell_file.exists():
                try:
                    prev = json.loads(cell_file.read_text(encoding="utf-8"))
                    prev_infra = int(
                        prev.get("infra_errors", prev.get("infra_error_count", 0)) or 0
                    )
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
