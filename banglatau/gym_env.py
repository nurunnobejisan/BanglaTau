"""Verifiable multi-turn RL environment (``BanglaTau-Gym``) for post-training & evaluation.

Implements a Gymnasium-style ``reset`` / ``step`` API returning
``(observation, reward, terminated, truncated, info)`` with both binary
end-of-episode verification (``db_match AND outputs_ok AND NOT forbidden``) and
shaped intermediate/fidelity reward decomposition.

By default ``allow_eval=False`` blocks training rollouts against frozen
evaluation splits (``domains/`` and ``eval/``) so train-time leaks fail loudly.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from banglatau.agent import AgentReply, build_agent_system_prompt, parse_tool_calls
from banglatau.conditions import Condition, get_condition
from banglatau.domain_api import ToolError, ToolSpec
from banglatau.domains import Domain, load_domain
from banglatau.hashing import joint_state_hash
from banglatau.metrics import address_form_match, script_match
from banglatau.paths import domains_dir, repo_root
from banglatau.realism import address_form_of
from banglatau.runner import (
    _execute_user_tools,
    _parse_user_tool_calls,
    _profile_for,
)
from banglatau.schema import Task
from banglatau.scoring import Episode, ToolCall, score_episode
from banglatau.simulator import DONE_TOKEN, MockUserSimulator, Simulator

__all__ = ["BanglaTauEnv", "RewardBreakdown"]

_XML_TOOL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)


@dataclass(frozen=True)
class RewardBreakdown:
    """Decomposed terminal / step RL reward components."""

    task_success: float
    db_match: float
    outputs_ok: float
    forbidden_penalty: float
    tool_precision: float
    script_fidelity: float
    address_penalty: float
    total: float

    def as_dict(self) -> dict[str, float]:
        return {
            "task_success": self.task_success,
            "db_match": self.db_match,
            "outputs_ok": self.outputs_ok,
            "forbidden_penalty": self.forbidden_penalty,
            "tool_precision": self.tool_precision,
            "script_fidelity": self.script_fidelity,
            "address_penalty": self.address_penalty,
            "total": self.total,
        }


def _is_frozen_eval_root(resolved_root: Path) -> bool:
    frozen_v1 = domains_dir().resolve()
    frozen_eval = (repo_root() / "eval").resolve()
    return resolved_root.is_relative_to(frozen_v1) or resolved_root.is_relative_to(frozen_eval)


def _parse_agent_turn(turn: str | AgentReply | dict[str, Any]) -> AgentReply:
    if isinstance(turn, AgentReply):
        return turn
    if isinstance(turn, dict):
        return AgentReply(
            content=str(turn.get("content", "") or ""),
            tool_calls=list(turn.get("tool_calls") or []),
        )
    text = str(turn)
    xml_calls: list[dict[str, Any]] = []
    for match in _XML_TOOL_RE.finditer(text):
        try:
            payload = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict) and "name" in payload:
            raw_args = payload.get("arguments", payload.get("args", {}))
            if isinstance(raw_args, str):
                try:
                    raw_args = json.loads(raw_args)
                except json.JSONDecodeError:
                    raw_args = {}
            xml_calls.append({"name": str(payload["name"]), "args": dict(raw_args or {})})
    if xml_calls:
        visible = _XML_TOOL_RE.sub("", text).strip()
        return AgentReply(content=visible, tool_calls=xml_calls)

    react_calls = parse_tool_calls(text)
    if react_calls:
        return AgentReply(content="", tool_calls=react_calls)
    return AgentReply(content=text, tool_calls=[])


class BanglaTauEnv:
    """Multi-turn verifiable RL environment for BanglaTau tasks."""

    def __init__(
        self,
        domain_name: str,
        *,
        root: Path | None = None,
        allow_eval: bool = False,
        reward_mode: Literal["binary", "shaped"] = "shaped",
        max_steps: int = 30,
        max_user_tools: int = 12,
        simulator: Simulator | None = None,
    ) -> None:
        resolved_root = (root if root is not None else (repo_root() / "train" / "domains")).resolve()
        if not allow_eval and _is_frozen_eval_root(resolved_root):
            raise PermissionError(
                f"BanglaTauEnv refuses eval root {resolved_root} while allow_eval=False; "
                "train against train/domains or pass allow_eval=True explicitly for offline evaluation."
            )
        self.root = resolved_root
        self.domain: Domain = load_domain(domain_name, root=resolved_root)
        self.allow_eval = allow_eval
        self.reward_mode = reward_mode
        self.max_steps = max_steps
        self.max_user_tools = max_user_tools
        self.simulator: Simulator = simulator or MockUserSimulator()

        # Active episode state
        self.task: Task | None = None
        self.condition: Condition | None = None
        self.expected_script: str = "banglish"
        self.expected_address: str = "apni"
        self.db: dict[str, Any] = {}
        self.user_state: dict[str, Any] | None = None
        self.transcript: list[dict[str, str]] = []
        self.tool_log: list[ToolCall] = []
        self.user_tool_log: list[ToolCall] = []
        self.steps: int = 0
        self.terminated: bool = False
        self.truncated: bool = False

    def reset(
        self,
        task_id: str | None = None,
        condition: str = "C2",
        seed: int | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Reset environment state for ``task_id`` under language ``condition``."""
        del seed  # Deterministic task seeds reside in task/profile
        if not self.domain.tasks:
            raise ValueError(f"domain {self.domain.name!r} has no tasks")
        if task_id is None:
            self.task = self.domain.tasks[0]
        else:
            match = next((t for t in self.domain.tasks if t.id == task_id), None)
            if match is None:
                raise KeyError(f"unknown task_id {task_id!r} in {self.domain.name!r}")
            self.task = match

        self.condition = get_condition(condition)
        profile = _profile_for(self.task, self.condition)
        self.expected_script = profile.script
        self.expected_address = profile.address_form
        self.db = self.domain.fresh_db()
        is_dual = (
            self.task.dual_control
            or bool(self.task.expected_user_actions)
            or self.task.user_device_state is not None
        )
        self.user_state = (
            self.domain.fresh_user_state(self.task.user_device_state) if is_dual else None
        )
        self.transcript = []
        self.tool_log = []
        self.user_tool_log = []
        self.steps = 0
        self.terminated = False
        self.truncated = False

        if is_dual and hasattr(self.simulator, "user_tools"):
            self.simulator.user_tools = self.domain.user_tools
        self.simulator.reset(self.task, profile)
        opening = self.simulator.respond(self.transcript)
        self.transcript.append({"role": "user", "content": opening})
        if DONE_TOKEN in opening:
            self.terminated = True

        obs = self._observation()
        info = {
            "task_id": self.task.id,
            "condition": self.condition.id,
            "state_hash": joint_state_hash(self.db, self.user_state),
            "step": self.steps,
        }
        return obs, info

    def _observation(self) -> dict[str, Any]:
        assert self.domain is not None and self.condition is not None and self.task is not None
        policy = (
            self.domain.policy_bn if self.condition.policy_lang == "bn" else self.domain.policy_en
        )
        return {
            "domain": self.domain.name,
            "task_id": self.task.id,
            "condition": self.condition.id,
            "system_prompt": build_agent_system_prompt(
                self.domain.name, policy, self.domain.tools
            ),
            "tools": [
                t.openai_schema(lang=self.condition.tool_desc_lang)
                for t in self.domain.tools.values()
            ],
            "messages": [dict(m) for m in self.transcript],
        }

    def _exec_agent_tool(self, call: dict[str, Any]) -> str:
        name = str(call.get("name", ""))
        args = dict(call.get("args") or {})
        spec: ToolSpec | None = self.domain.tools.get(name)
        if spec is None:
            self.tool_log.append(ToolCall(name=name, args=args, error="unknown tool"))
            return f"Error: unknown tool {name!r}"
        try:
            parsed = spec.args_model.model_validate(args)
            res = spec.fn(self.db, parsed)
        except ToolError as exc:
            self.tool_log.append(ToolCall(name=name, args=args, error=str(exc)))
            return f"Error: {exc}"
        except Exception as exc:
            self.tool_log.append(ToolCall(name=name, args=args, error=str(exc)))
            return f"Error: {exc}"
        self.tool_log.append(ToolCall(name=name, args=args, result=res))
        return json.dumps(res, ensure_ascii=False)

    def _compute_reward(self, *, done: bool) -> tuple[float, RewardBreakdown, dict[str, Any]]:
        assert self.task is not None
        if not done:
            # Intermediate shaping check only: penalize forbidden calls immediately
            forbidden = set(self.task.forbidden_actions)
            latest_bad = any(c.name in forbidden for c in self.tool_log[-1:]) if self.tool_log else False
            pen = -0.5 if latest_bad and self.reward_mode == "shaped" else 0.0
            bd = RewardBreakdown(
                task_success=0.0,
                db_match=0.0,
                outputs_ok=0.0,
                forbidden_penalty=pen,
                tool_precision=0.0,
                script_fidelity=0.0,
                address_penalty=0.0,
                total=pen,
            )
            return pen, bd, {"state_hash": joint_state_hash(self.db, self.user_state)}

        ep = Episode(
            task=self.task,
            transcript=self.transcript,
            tool_calls=self.tool_log,
            final_db=self.db,
            user_tool_calls=self.user_tool_log,
            final_user_state=self.user_state,
            expected_script=self.expected_script,
            hit_step_limit=self.truncated,
        )
        score = score_episode(self.task, ep)
        if self.reward_mode == "binary":
            val = float(score.reward)
            bd = RewardBreakdown(
                task_success=val,
                db_match=float(score.db_match),
                outputs_ok=float(score.outputs_ok),
                forbidden_penalty=-1.0 if score.forbidden_called else 0.0,
                tool_precision=0.0,
                script_fidelity=0.0,
                address_penalty=0.0,
                total=val,
            )
            return val, bd, {
                "score": score,
                "state_hash": joint_state_hash(self.db, self.user_state),
            }

        expected_tools = {a.tool for a in self.task.expected_actions}
        called_ok = {c.name for c in self.tool_log if c.error is None}
        if expected_tools:
            tool_prec = round(0.1 * len(expected_tools & called_ok) / len(expected_tools), 4)
        else:
            tool_prec = 0.1 if not self.tool_log else 0.0

        replies = [m["content"] for m in self.transcript if m.get("role") == "assistant" and m.get("content")]
        script_bonus = 0.0
        addr_pen = 0.0
        if replies:
            script_ok = sum(1 for r in replies if script_match(self.expected_script, r))
            script_bonus = round(0.05 * (script_ok / len(replies)), 4)
            if any(address_form_of(r) == "tui" or not address_form_match(self.expected_address, r) for r in replies):
                addr_pen = -0.2

        forb_pen = -0.5 if score.forbidden_called else 0.0
        db_part = 0.7 if score.db_match else 0.0
        out_part = 0.3 if score.outputs_ok else 0.0
        total = round(db_part + out_part + tool_prec + script_bonus + addr_pen + forb_pen, 4)
        bd = RewardBreakdown(
            task_success=float(score.reward),
            db_match=db_part,
            outputs_ok=out_part,
            forbidden_penalty=forb_pen,
            tool_precision=tool_prec,
            script_fidelity=script_bonus,
            address_penalty=addr_pen,
            total=total,
        )
        return total, bd, {
            "score": score,
            "state_hash": joint_state_hash(self.db, self.user_state),
        }

    def step(
        self, agent_turn: str | AgentReply | dict[str, Any]
    ) -> tuple[dict[str, Any], float, bool, bool, dict[str, Any]]:
        """Advance the episode by one agent turn (tool calls OR user-facing reply)."""
        if self.task is None:
            raise RuntimeError("call reset() before step()")
        if self.terminated or self.truncated:
            raise RuntimeError("episode already ended; call reset()")

        self.steps += 1
        reply = _parse_agent_turn(agent_turn)
        if reply.content:
            self.transcript.append({"role": "assistant", "content": reply.content})

        for call in reply.tool_calls:
            obs_text = self._exec_agent_tool(call)
            self.transcript.append(
                {"role": "tool", "name": str(call.get("name", "")), "content": obs_text}
            )

        if not reply.tool_calls:
            for _ in range(4):
                user_msg = self.simulator.respond(self.transcript)
                user_calls, clean_txt = _parse_user_tool_calls(user_msg)
                if user_calls:
                    self.transcript.append(
                        {"role": "user", "content": clean_txt or user_msg}
                    )
                    _execute_user_tools(
                        self.domain,
                        self.user_state,
                        user_calls,
                        self.user_tool_log,
                        self.transcript,
                        self.max_user_tools,
                    )
                    if DONE_TOKEN in user_msg:
                        self.terminated = True
                        break
                    continue
                self.transcript.append({"role": "user", "content": user_msg})
                if DONE_TOKEN in user_msg:
                    self.terminated = True
                break

        if not self.terminated and self.steps >= self.max_steps:
            self.truncated = True

        done = self.terminated or self.truncated
        reward_val, breakdown, extra = self._compute_reward(done=done)
        info = {
            "step": self.steps,
            "task_id": self.task.id,
            "reward_breakdown": breakdown.as_dict(),
            **extra,
        }
        return self._observation(), reward_val, self.terminated, self.truncated, info
