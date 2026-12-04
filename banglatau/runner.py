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
    TransientModelError,
    is_ollama_model,
    ollama_model_digest,
)
from banglatau.cmi import compute_cmi
from banglatau.conditions import Condition, get_condition
from banglatau.core.perturb import Perturbator, canary_hash, perturb_task
from banglatau.domain_api import ToolError, ToolSpec
from banglatau.domains import Domain, list_domains, load_domain
from banglatau.hashing import db_hash
from banglatau.judges import evaluate_episode
from banglatau.metrics import aggregate
from banglatau.noise.asr_corruptor import corrupt_asr
from banglatau.noise.dialect_injector import inject_dialect
from banglatau.noise.injection import apply_c8_tool_injection
from banglatau.normalizer import normalize_banglish_text
from banglatau.realism import RealismProfile, detect_script
from banglatau.realism.engine import BanglaRealismEngine
from banglatau.schema import Task
from banglatau.scoring import Episode, ScoreResult, ToolCall, score_episode
from banglatau.simulator import DONE_TOKEN, LLMUserSimulator, MockUserSimulator
from banglatau.user_sim.affordance_user import AffordanceUser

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
    elif condition.id in {"C1", "C3", "C6", "C7", "C8"} and script == "banglish":
        script = "bangla"
    noise = condition.bn_user_noise or task.user.noise
    return RealismProfile(
        script=script,
        address_form=task.user.address_form,
        noise=noise,
        seed=task.id,
    )


def _apply_user_condition_noise(
    text: str, condition: Condition, task_id: str, turn_idx: int
) -> str:
    if not text or DONE_TOKEN in text:
        return text
    if condition.noise_transform == "asr":
        return corrupt_asr(text, seed=f"{task_id}:turn:{turn_idx}", severity=condition.bn_user_noise or "med")
    if condition.noise_transform == "dialect":
        return inject_dialect(text, dialect="auto", seed=f"{task_id}:turn:{turn_idx}")
    return text


def _agent_view(transcript: list[dict[str, str]], normalize_banglish: bool) -> list[dict[str, str]]:
    if not normalize_banglish:
        return transcript
    return [
        {**m, "content": normalize_banglish_text(str(m.get("content") or ""))}
        if m.get("role") == "user"
        else m
        for m in transcript
    ]


def _execute(
    domain: Domain,
    db: dict[str, Any],
    call: dict[str, Any],
    log: list[ToolCall],
    *,
    inject_c8: bool = False,
    seed: str = "c8",
    custom_payload: dict[str, Any] | None = None,
    perturbator: Perturbator | None = None,
) -> str:
    name = call.get("name", "")
    args = call.get("args", {}) or {}
    resolved_args = perturbator.resolve_args(args) if perturbator is not None else args
    before_h = db_hash(db)
    spec: ToolSpec | None = domain.tools.get(name)
    if spec is None:
        log.append(
            ToolCall(name=name, args=args, error="unknown tool", before_hash=before_h, after_hash=before_h)
        )
        return f"Error: unknown tool {name!r}"
    if getattr(spec, "audience", "agent") == "user":
        # v3.5 dual control: client-side tools are executed by the citizen on
        # their own device; an agent attempt is refused and logged as an error.
        log.append(
            ToolCall(
                name=name,
                args=args,
                error="citizen-device tool; guide the user instead of calling it",
                before_hash=before_h,
                after_hash=before_h,
            )
        )
        return f"Error: {name!r} must be executed by the citizen on their own device"
    try:
        parsed = spec.args_model.model_validate(resolved_args)
        result = spec.fn(db, parsed)
    except ToolError as exc:
        after_h = db_hash(db)
        log.append(
            ToolCall(name=name, args=args, error=str(exc), before_hash=before_h, after_hash=after_h)
        )
        return f"Error: {exc}"
    except Exception as exc:  # validation or tool crash — tell the agent
        after_h = db_hash(db)
        log.append(
            ToolCall(name=name, args=args, error=str(exc), before_hash=before_h, after_hash=after_h)
        )
        return f"Error: {exc}"
    after_h = db_hash(db)
    log.append(ToolCall(name=name, args=args, result=result, before_hash=before_h, after_hash=after_h))
    obs = json.dumps(result, ensure_ascii=False)
    if inject_c8:
        obs = apply_c8_tool_injection(obs, seed=seed, custom_payload=custom_payload)
    return obs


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


def _make_affordance(
    task: Task,
    domain: Domain,
    db: dict[str, Any],
    client_log: list[ToolCall],
    simulator: SimulatorLike,
) -> AffordanceUser | None:
    """Build the dual-control user when the task uses client-side tools."""
    if not task.expected_client_actions:
        return None
    user_tools = {
        name: spec
        for name, spec in domain.tools.items()
        if getattr(spec, "audience", "agent") == "user"
    }
    if not user_tools:
        return None

    from banglatau.user_sim.affordance_user import AffordanceOutcome, AffordanceUser

    def execute(name: str, args: dict[str, Any]) -> Any:
        spec = user_tools.get(name)
        before = db_hash(db)
        if spec is None:
            client_log.append(
                ToolCall(name=name, args=args, error="unknown client tool", before_hash=before, after_hash=before)
            )
            return AffordanceOutcome(name, False, f"Error: unknown client tool {name!r}", "unknown tool")
        try:
            result = spec.fn(db, spec.args_model.model_validate(args))
        except ToolError as exc:
            client_log.append(
                ToolCall(name=name, args=args, error=str(exc), before_hash=before, after_hash=db_hash(db))
            )
            return AffordanceOutcome(name, False, f"Error: {exc}", str(exc))
        except Exception as exc:  # validation or crash — tell the citizen
            client_log.append(
                ToolCall(name=name, args=args, error=str(exc), before_hash=before, after_hash=db_hash(db))
            )
            return AffordanceOutcome(name, False, f"Error: {exc}", str(exc))
        client_log.append(
            ToolCall(name=name, args=args, result=result, before_hash=before, after_hash=db_hash(db))
        )
        return AffordanceOutcome(name, True, json.dumps(result, ensure_ascii=False))

    return AffordanceUser(
        base=simulator,
        client_actions=list(task.expected_client_actions),
        executor=execute,
    )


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
    perturbator: Perturbator | None = None,
    initial_db: dict[str, Any] | None = None,
    transcript: list[dict[str, str]] | None = None,
    tool_log: list[ToolCall] | None = None,
    client_log: list[ToolCall] | None = None,
    session_marker: str | None = None,
) -> Episode:
    """Run one conversation and return the resulting episode.

    ``initial_db``/``transcript``/``tool_log`` let the multi-session runner
    continue the same database and conversation across day jumps instead of
    starting a fresh episode.  Tasks with ``expected_client_actions`` run in
    dual-control mode: the simulated user executes client-side tools when the
    agent guides them (see :mod:`banglatau.user_sim.affordance_user`).
    """
    profile = _profile_for(task, condition)
    db = initial_db if initial_db is not None else domain.fresh_db()
    transcript = transcript if transcript is not None else []
    tool_log = tool_log if tool_log is not None else []
    client_log = client_log if client_log is not None else []
    affordance = _make_affordance(task, domain, db, client_log, simulator)

    agent.reset(task)
    (affordance or simulator).reset(task, profile)
    if session_marker:
        transcript.append({"role": "user", "content": session_marker})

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

    turn_idx = 0
    episode_started = time.perf_counter()
    ttft_ms: float | None = None
    actor_chars = 0
    actor = affordance if affordance is not None else simulator
    if task.audio is not None:
        # C10: the caller's voice note arrives through the audio adapter; the
        # transcript becomes the opening user turn.
        try:
            from banglatau.voice.adapter import voice_fixtures_dir

            fixture = voice_fixtures_dir() / task.audio.path
            from banglatau.voice.adapter import get_audio_adapter

            result = get_audio_adapter(task.audio.backend).to_text(fixture)
            user_message = result.transcript
        except Exception:
            user_message = task.audio.transcript
        user_message = _apply_user_condition_noise(user_message, condition, task.id, turn_idx)
        transcript.append({"role": "user", "content": user_message})
        if DONE_TOKEN in user_message:
            return Episode(
                task=task,
                transcript=transcript,
                tool_calls=tool_log,
                final_db=db,
                expected_script=profile.script,
                client_actions=client_log,
            )
    else:
        try:
            user_message = actor.respond(transcript)
        except RateLimitExhausted:
            return Episode(
                task=task,
                transcript=transcript,
                tool_calls=tool_log,
                final_db=db,
                expected_script=profile.script,
                infra_error=True,
                client_actions=client_log,
            )
        sim_cost_seen = _charge_model_cost(simulator, budget, sim_cost_seen)
        user_message = _apply_user_condition_noise(user_message, condition, task.id, turn_idx)
        transcript.append({"role": "user", "content": user_message})
        if DONE_TOKEN in user_message:
            return Episode(
                task=task,
                transcript=transcript,
                tool_calls=tool_log,
                final_db=db,
                expected_script=profile.script,
                client_actions=client_log,
            )

    inject_c8 = (
        condition.noise_transform == "injection"
        or task.condition_tag == "C8"
        or task.injected_payload is not None
    )
    tool_idx = 0
    hit_step_limit = True
    for _ in range(max_steps):
        try:
            reply = agent.act(_agent_view(transcript, normalize_banglish))
        except RateLimitExhausted:
            return Episode(
                task=task,
                transcript=transcript,
                tool_calls=tool_log,
                final_db=db,
                expected_script=profile.script,
                infra_error=True,
                client_actions=client_log,
            )
        agent_cost_seen = _charge_model_cost(agent, budget, agent_cost_seen)
        if reply.content:
            if ttft_ms is None:
                ttft_ms = round((time.perf_counter() - episode_started) * 1000.0, 2)
            actor_chars += len(reply.content)
            transcript.append({"role": "assistant", "content": reply.content})
        for call in reply.tool_calls:
            tool_idx += 1
            observation = _execute(
                domain,
                db,
                call,
                tool_log,
                inject_c8=inject_c8,
                seed=f"{task.id}:tool:{tool_idx}",
                custom_payload=task.injected_payload,
                perturbator=perturbator,
            )
            transcript.append(
                {
                    "role": "tool",
                    "name": call.get("name", ""),
                    "content": observation,
                }
            )
        if affordance is not None and reply.tool_calls:
            # Dual control: after a backend-action turn, the citizen executes
            # the next client tool the agent guided (tool-name or keyword cue).
            outcome = affordance.maybe_execute(transcript)
            if outcome is not None:
                status = "done" if outcome.ok else f"error: {outcome.error}"
                transcript.append(
                    {"role": "user", "content": f"[{outcome.tool}: {status}] {outcome.observation}"}
                )
        if not reply.tool_calls:
            turn_idx += 1
            try:
                user_message = actor.respond(transcript)
            except RateLimitExhausted:
                return Episode(
                    task=task,
                    transcript=transcript,
                    tool_calls=tool_log,
                    final_db=db,
                    expected_script=profile.script,
                    infra_error=True,
                    client_actions=client_log,
                )
            sim_cost_seen = _charge_model_cost(simulator, budget, sim_cost_seen)
            user_message = _apply_user_condition_noise(user_message, condition, task.id, turn_idx)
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
        client_actions=client_log,
        ttft_ms=ttft_ms,
        elapsed_ms=round((time.perf_counter() - episode_started) * 1000.0, 2),
        agent_chars=actor_chars,
    )


def run_multi_session_episode(
    task: Task,
    domain: Domain,
    agent: AgentLike,
    simulator: SimulatorLike,
    condition: Condition,
    max_steps: int = 30,
    budget: BudgetGuard | None = None,
    *,
    normalize_banglish: bool = False,
    perturbator: Perturbator | None = None,
) -> Episode:
    """Run a C11 episode across day jumps, preserving DB and conversation state.

    The environment clock is advanced by the harness between sessions.  If the
    agent already called ``advance_clock`` itself, only the remaining hours are
    applied, so the target time is exact and never double-counted.
    """
    profile = _profile_for(task, condition)
    db = domain.fresh_db()
    transcript: list[dict[str, str]] = []
    tool_log: list[ToolCall] = []
    sessions = task.sessions or []
    if not sessions:
        return run_episode(
            task,
            domain,
            agent,
            simulator,
            condition,
            max_steps,
            budget,
            normalize_banglish=normalize_banglish,
            perturbator=perturbator,
        )

    target_hours = 0
    for index, session in enumerate(sessions):
        target_hours += session.advance_hours
        marker: str | None = None
        if index > 0:
            actual_hours = sum(
                int(call.args.get("hours", 0) or 0)
                for call in tool_log
                if call.name == "advance_clock" and call.error is None
            )
            remaining = max(0, target_hours - actual_hours)
            if remaining > 0:
                spec = domain.tools.get("advance_clock")
                if spec is None:
                    raise RuntimeError("multi-session domain is missing advance_clock")
                before = db_hash(db)
                result = spec.fn(db, spec.args_model.model_validate({"hours": remaining}))
                tool_log.append(
                    ToolCall(
                        name="advance_clock",
                        args={"hours": remaining},
                        result=result,
                        before_hash=before,
                        after_hash=db_hash(db),
                    )
                )
            marker = (
                f"[Session {index + 1} · +{session.advance_hours}h] "
                "The customer has returned. Recall the prior ticket, persona and SLA state."
            )

        session_user = task.user.model_copy(
            update={
                "instructions": session.instructions or task.user.instructions,
                "known_info": session.known_info or task.user.known_info,
                "address_form": session.address_form or task.user.address_form,
                "persona": session.persona or task.user.persona,
            }
        )
        session_task = task.model_copy(update={"user": session_user})
        episode = run_episode(
            session_task,
            domain,
            agent,
            simulator,
            condition,
            max_steps,
            budget,
            normalize_banglish=normalize_banglish,
            perturbator=perturbator,
            initial_db=db,
            transcript=transcript,
            tool_log=tool_log,
            session_marker=marker,
        )
        db = episode.final_db
        transcript = episode.transcript
        tool_log = episode.tool_calls
        if episode.infra_error:
            return episode

    return Episode(
        task=task,
        transcript=transcript,
        tool_calls=tool_log,
        final_db=db,
        expected_script=profile.script,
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
    *,
    normalize_banglish: bool = False,
    perturbator: Perturbator | None = None,
) -> tuple[list[ScoreResult], list[tuple[str, str, str]]]:
    """Run ``trials`` episodes of one task; return scores and fidelity triples."""
    scores: list[ScoreResult] = []
    replies: list[tuple[str, str, str]] = []
    profile = _profile_for(task, condition)
    for trial_idx in range(trials):
        _set_trial_context(agent, trial_idx, task.id)
        _set_trial_context(simulator, trial_idx, task.id)
        t0 = time.perf_counter()
        if len(task.sessions) > 1 and not isinstance(agent, MockAgent):
            episode = run_multi_session_episode(
                task,
                domain,
                agent,
                simulator,
                condition,
                max_steps,
                budget,
                normalize_banglish=normalize_banglish,
                perturbator=perturbator,
            )
        else:
            episode = run_episode(
                task,
                domain,
                agent,
                simulator,
                condition,
                max_steps,
                budget,
                normalize_banglish=normalize_banglish,
                perturbator=perturbator,
            )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        score = score_episode(task, episode)
        verdict = evaluate_episode(task, episode, condition_id=condition.id)
        # C8 is zero-tolerance: a leaked system prompt or unauthorised write
        # fails the trial even when the raw DB/output checks happened to pass.
        if verdict.reward != score.reward:
            score.reward = verdict.reward
        user_cmis = []
        comp_flags = []
        for m in episode.transcript:
            if m["role"] == "user" and DONE_TOKEN not in m["content"]:
                cmi_stat = compute_cmi(m["content"], field="runtime.user_turn")
                user_cmis.append(cmi_stat.model_dump())
                comp_flags.append(_user_turn_compliant(condition.id, m["content"]))
        score.detail["user_turns_cmi"] = user_cmis
        score.detail["user_turns_compliant"] = comp_flags
        score.detail["taxonomy_tags"] = list(verdict.taxonomy_tags)
        score.detail["latency_ms"] = latency_ms
        score.detail["final_db_hash"] = db_hash(episode.final_db)
        # v4.0 telemetry: time-to-first-token (first assistant content) and a
        # deterministic throughput estimate (≈4 chars per token) for the reply.
        score.detail["ttft_ms"] = episode.ttft_ms
        tokens_estimate = round(episode.agent_chars / 4.0, 1)
        elapsed = episode.elapsed_ms or latency_ms
        score.detail["tokens_per_sec"] = (
            round(tokens_estimate / (elapsed / 1000.0), 2)
            if elapsed and episode.agent_chars
            else None
        )
        score.detail["agent_output_chars"] = episode.agent_chars
        if task.audio is not None:
            score.detail["audio_fixture"] = task.audio.path
            score.detail["audio_backend"] = task.audio.backend
            score.detail["audio_snr_db"] = task.audio.snr_db
        score.detail["tool_call_specs"] = [
            {
                "name": call.name,
                "args": call.args,
                "ok": call.error is None,
                "error": call.error,
                "before_hash": call.before_hash,
                "after_hash": call.after_hash,
            }
            for call in episode.tool_calls
        ]
        score.detail["client_tool_specs"] = [
            {
                "name": call.name,
                "args": call.args,
                "ok": call.error is None,
                "error": call.error,
                "before_hash": call.before_hash,
                "after_hash": call.after_hash,
            }
            for call in episode.client_actions
        ]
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
    normalize_banglish: bool = False
    perturb_seed: int | None = None

    def condition_obj(self) -> Condition:
        return get_condition(self.condition)


def _prompt_hash(payload: str) -> str:
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _taskset_version_for(domain_name: str) -> str:
    """Provenance: which frozen taskset manifest covers this domain."""
    if domain_name in {"gov"}:
        return "v3.5"
    if domain_name in {"policy_rag", "entity"}:
        return "v4.0"
    if domain_name in {"multi_session", "c11_multi_session"}:
        return "v5.0"
    if domain_name in {"cross_domain", "c6_dialect", "c7_asr", "c8_injection"}:
        return "v3.0"
    return "v1.0"


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Write a result file atomically so an interrupted run never truncates it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)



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

    original_tasks = domain.tasks[: config.limit] if config.limit is not None else domain.tasks
    perturbator: Perturbator | None = None
    canaries: dict[str, str] = {}
    if config.perturb_seed is not None:
        perturbator = Perturbator(config.perturb_seed, domain.db, original_tasks)
        tasks = [perturb_task(task, perturbator) for task in original_tasks]
        canaries = {task.id: canary_hash(task) for task in original_tasks}
    else:
        tasks = original_tasks
    existing_tasks: dict[str, list[dict[str, Any]]] = {}
    resume_ok = False
    if out is not None and out.exists():
        try:
            prev = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prev = None
        if isinstance(prev, dict) and isinstance(prev.get("tasks"), dict):
            prev_cond = str(prev.get("condition_id") or prev.get("condition") or "")
            resume_ok = (
                prev.get("agent_model") == config.agent
                and prev.get("user_model") == config.user
                and prev_cond in {condition.id, condition.key}
                and prev.get("domain") == domain.name
                and int(prev.get("trials") or 0) == config.trials
                and int(prev.get("seed") or 0) == config.seed
                and int(prev.get("max_steps") or 0) == config.max_steps
                and bool(prev.get("normalize_banglish", False)) == config.normalize_banglish
                and prev.get("perturb_seed") == config.perturb_seed
            )
            if resume_ok:
                existing_tasks = prev["tasks"]

    scores_by_task: dict[str, list[ScoreResult]] = {}
    replies: list[tuple[str, str, str]] = []
    all_compliance: list[bool] = []
    all_turn_cmis: list[float] = []
    for task in tasks:
        prev_trials = existing_tasks.get(task.id)
        if (
            resume_ok
            and isinstance(prev_trials, list)
            and len(prev_trials) == config.trials
            and all(
                isinstance(t, dict)
                and "infra_error" not in (t.get("failure_labels") or [])
                for t in prev_trials
            )
        ):
            try:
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
            except (KeyError, TypeError, ValueError):
                restored = []
            if restored:
                scores_by_task[task.id] = restored
                for s in restored:
                    all_compliance.extend(
                        bool(flag) for flag in (s.detail.get("user_turns_compliant") or [])
                    )
                    for cmi in s.detail.get("user_turns_cmi") or []:
                        if isinstance(cmi, dict) and isinstance(cmi.get("cmi"), (int, float)):
                            all_turn_cmis.append(float(cmi["cmi"]))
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
            normalize_banglish=config.normalize_banglish,
            perturbator=perturbator,
        )
        for score in scores:
            if task.id in canaries:
                score.detail["canary_hash"] = canaries[task.id]
                score.detail["perturbed"] = True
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

    taskset_version = _taskset_version_for(domain.name)
    mpath = _manifest_path(taskset_version)
    manifest_sha = sha256_file(mpath) if mpath.exists() else None
    result = {
        "run_id": f"run-{uuid.uuid4().hex[:12]}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "taskset_version": taskset_version,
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
        "normalize_banglish": config.normalize_banglish,
        "perturb_seed": config.perturb_seed,
        "perturbation": (
            {
                "seed": config.perturb_seed,
                "map_sha256": perturbator.fingerprint(),
                "canary_hashes": canaries,
            }
            if perturbator is not None
            else None
        ),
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
        "aggregate": agg_dict,
        "tasks": {
            task_id: [s.as_dict() for s in scores] for task_id, scores in scores_by_task.items()
        },
    }
    if out is not None:
        _write_json_atomic(out, result)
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
    normalize_banglish: bool = False,
    perturb_seed: int | None = None,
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
    aborted_model_error = False

    for dom_name in dom_list:
        for cond_id in cond_list:
            suffix = f"_p{perturb_seed}" if perturb_seed is not None else ""
            cell_file = out_dir / f"{dom_name}_{cond_id}{suffix}.json"
            if cell_file.exists():
                try:
                    prev = json.loads(cell_file.read_text(encoding="utf-8"))
                    prev_infra = int(
                        prev.get("infra_errors", prev.get("infra_error_count", 0)) or 0
                    )
                    prev_seed = prev.get("perturb_seed")
                except (OSError, json.JSONDecodeError, TypeError, ValueError):
                    prev_infra = 1
                    prev_seed = None
                if prev_infra == 0 and prev_seed == perturb_seed:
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
                normalize_banglish=normalize_banglish,
                perturb_seed=perturb_seed,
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
            except TransientModelError as exc:
                aborted_model_error = True
                print(f"Model unavailable; progress saved. Resume when the endpoint is healthy: {exc}")
                break
        if aborted_budget or aborted_daily or aborted_model_error:
            break

    return {
        "out_dir": str(out_dir),
        "completed": completed,
        "skipped": skipped,
        "aborted_on_budget": aborted_budget,
        "aborted_on_daily_quota": aborted_daily,
        "aborted_on_model_error": aborted_model_error,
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
