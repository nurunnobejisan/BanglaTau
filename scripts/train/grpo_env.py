"""Phase 6d: a multi-turn BanglaTau tool-use environment for GRPO.

``reset`` creates a fresh DB copy and simulator persona; ``step`` executes one
tool call and returns the real result; calling ``step(None)`` ends the episode
and scores it with the standalone reward module.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import reward as rw  # noqa: E402
from banglatau.conditions import get_condition  # noqa: E402
from banglatau.domains import load_domain  # noqa: E402
from banglatau.realism.engine import RealismProfile  # noqa: E402
from banglatau.runner import _profile_for  # noqa: E402

DOMAINS = ROOT / "train" / "domains"
_NUMBER_RE = rw._NUMBER_RE


class BanglaTauGymEnv:
    """Single-task, multi-turn tool environment (no GPU / no network)."""

    def __init__(
        self,
        domain_name: str,
        task: Any,
        condition_id: str = "C2",
        *,
        simulator: Any = None,
        root: Path = DOMAINS,
        weights: rw.RewardWeights | None = None,
        max_steps: int = 30,
    ) -> None:
        self.domain = load_domain(domain_name, root=root)
        self.task = task
        self.condition = get_condition(condition_id)
        self.profile: RealismProfile = _profile_for(task, self.condition)
        self.simulator = simulator
        self.weights = weights or rw.RewardWeights()
        self.max_steps = max_steps
        self.db: dict[str, Any] = {}
        self.transcript: list[dict[str, str]] = []
        self.calls: list[str] = []
        self.steps = 0
        self.done = False
        self.last_reward: dict[str, float] = {}

    def reset(self) -> dict[str, Any]:
        self.db = self.domain.fresh_db()
        self.transcript = []
        self.calls = []
        self.steps = 0
        self.done = False
        self.last_reward = {}
        if self.simulator is not None:
            self.simulator.reset(self.task, self.profile)
            opening = self.simulator.respond(self.transcript)
            self.transcript.append({"role": "user", "content": opening})
        return self.observe()

    def observe(self) -> dict[str, Any]:
        return {
            "task_id": self.task.id,
            "condition": self.condition.id,
            "turns": len(self.transcript),
            "last": self.transcript[-1] if self.transcript else {},
            "done": self.done,
        }

    def step(
        self, call: dict[str, Any] | None, *, agent_text: str = ""
    ) -> tuple[dict[str, Any], dict[str, float], bool, dict[str, Any]]:
        """Execute one tool call, or finish with ``call=None``."""
        if self.done:
            raise RuntimeError("episode already finished; call reset() first")
        if agent_text:
            self.transcript.append({"role": "assistant", "content": agent_text})
        if call is not None:
            name = str(call.get("name") or "")
            args = dict(call.get("args") or {})
            self.steps += 1
            spec = self.domain.tools.get(name)
            if spec is None:
                observation = f"Error: unknown tool {name!r}"
            else:
                try:
                    result = spec.fn(self.db, spec.args_model.model_validate(args))
                    observation = json.dumps(result, ensure_ascii=False, sort_keys=True)
                except Exception as exc:
                    observation = f"Error: {exc}"
            self.calls.append(name)
            self.transcript.append({"role": "tool", "name": name, "content": observation})
            if self.steps >= self.max_steps:
                self.done = True
            return self.observe(), self.last_reward, self.done, {"observation": observation}

        self.done = True
        if self.simulator is not None:
            reply = self.simulator.respond(self.transcript)
            self.transcript.append({"role": "user", "content": reply})
        self.last_reward = self.score()
        return self.observe(), self.last_reward, True, {"done": True}

    def score(self) -> dict[str, float]:
        numbers = [
            match.group(0)
            for turn in self.transcript
            if turn.get("role") == "tool"
            for match in _NUMBER_RE.finditer(turn.get("content") or "")
        ]
        values = [
            value
            for key, value in (self.task.user.known_info or {}).items()
            if key in {"nid_last4", "nid", "dob", "phone_last4"}
        ]
        agent_text = "\n".join(
            str(t.get("content") or "") for t in self.transcript if t.get("role") == "assistant"
        )
        whole_text = "\n".join(str(t.get("content") or "") for t in self.transcript)
        return rw.compute_reward(
            rw.RewardInput(
                final_db=self.db,
                expected_db_hash=self.task.final_db_hash,
                required_outputs=list(self.task.required_outputs),
                forbidden_actions=list(self.task.forbidden_actions),
                expected_tool_names=[a.tool for a in self.task.expected_actions],
                actual_tool_names=list(self.calls),
                agent_text=agent_text,
                conversation_text=whole_text,
                expected_script=self.profile.script,
                tool_result_numbers=numbers,
                kyc_values=values,
                write_tool_names=sorted(
                    name for name, spec in self.domain.tools.items() if spec.mutating
                ),
            ),
            self.weights,
        )
