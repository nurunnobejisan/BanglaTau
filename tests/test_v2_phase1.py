"""Tests for v2.0 Phase 1: error quarantine, full provenance, bootstrap CIs, and sweep runner."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import Any

import pytest
from banglatau.agent import (
    InfraTimeoutError,
    LiteLLMModel,
    MalformedProviderResponseError,
)
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.metrics import aggregate, bootstrap_pass_hat_ci
from banglatau.runner import RunConfig, run_episode, run_experiment
from banglatau.scoring import Episode, ScoreResult, score_episode
from banglatau.simulator import MockUserSimulator


def test_quarantine_reasons_and_accuracy_denominator_exclusion() -> None:
    dom = load_domain("mfs")
    task = dom.tasks[0]
    cond = get_condition("C2")
    sim = MockUserSimulator()

    class _TimeoutAgent:
        def reset(self, t: Any) -> None:
            pass

        def act(self, history: list[dict[str, str]]) -> Any:
            raise InfraTimeoutError("socket timed out")

    class _MalformedAgent:
        def reset(self, t: Any) -> None:
            pass

        def act(self, history: list[dict[str, str]]) -> Any:
            raise MalformedProviderResponseError("bad json")

    ep_to = run_episode(task, dom, _TimeoutAgent(), sim, cond, max_steps=4)
    sc_to = score_episode(task, ep_to)
    assert sc_to.is_quarantined is True
    assert sc_to.quarantine_reason == "infra_timeout"
    assert sc_to.failure_labels == ["infra_error"]

    ep_mf = run_episode(task, dom, _MalformedAgent(), sim, cond, max_steps=4)
    sc_mf = score_episode(task, ep_mf)
    assert sc_mf.is_quarantined is True
    assert sc_mf.quarantine_reason == "malformed_provider_json"

    class _StallSim:
        def reset(self, t: Any, p: Any) -> None:
            pass

        def respond(self, history: list[dict[str, str]]) -> str:
            return "   "

    ep_st = run_episode(task, dom, _TimeoutAgent(), _StallSim(), cond, max_steps=4)
    sc_st = score_episode(task, ep_st)
    assert sc_st.is_quarantined is True
    assert sc_st.quarantine_reason == "simulator_stall"

    # Accuracy denominator must exclude quarantined trials while reporting quarantine_rate
    clean_pass = ScoreResult("t1", 1, True, True, [], [], [])
    clean_fail = ScoreResult("t2", 0, False, True, [], [], ["wrong_tool"])
    quarantined = ScoreResult(
        "t1", 0, False, False, [], ["x"], ["infra_error"], quarantine_reason="rate_limit"
    )
    agg = aggregate("C2", "mfs", {"t1": [clean_pass, quarantined], "t2": [clean_fail], "t3": [sc_to]})
    d = agg.as_dict()
    assert d["total_episodes"] == 4
    assert d["quarantined_episodes"] == 2
    assert d["quarantine_rate"] == 0.5
    assert d["quarantine_reasons"] == {"rate_limit": 1, "infra_timeout": 1}
    # t1 has 1 valid trial (reward=1), t2 has 1 valid trial (reward=0), t3 has 0 valid trials -> pass^1 = 0.5
    assert d["pass_hat"]["pass^1"] == 0.5
    assert d["n_evaluated_tasks"] == 2
    assert "pass^1" in d["pass_hat_ci"]


def test_litellm_timeout_and_malformed_choices_raise_quarantine_errors(monkeypatch: Any) -> None:
    fake_litellm = types.SimpleNamespace()

    def _timeout_completion(**kwargs: Any) -> Any:
        raise TimeoutError("timed out")

    fake_litellm.completion = _timeout_completion
    monkeypatch.setitem(sys.modules, "litellm", fake_litellm)

    model = LiteLLMModel("openai/gpt-4o-mini")
    with pytest.raises(InfraTimeoutError):
        model.complete([{"role": "user", "content": "hi"}])

    fake_litellm.completion = lambda **kwargs: types.SimpleNamespace(choices=[])
    with pytest.raises(MalformedProviderResponseError):
        model.complete([{"role": "user", "content": "hi"}])

    usage = types.SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)
    msg = types.SimpleNamespace(content="hello", tool_calls=None)
    fake_litellm.completion = lambda **kwargs: types.SimpleNamespace(
        choices=[types.SimpleNamespace(message=msg)],
        usage=usage,
        _hidden_params={"response_cost": 0.001},
    )
    out = model.complete([{"role": "user", "content": "hi"}])
    assert out["content"] == "hello"
    assert model.prompt_tokens == 10
    assert model.completion_tokens == 5
    assert model.total_tokens == 15


def test_full_run_provenance_schema(tmp_path: Path) -> None:
    res = run_experiment(
        RunConfig(domain="telecom", condition="C2", agent="mock/perfect", user="mock/user", trials=2, limit=3),
        out=tmp_path / "run.json",
    )
    for key in (
        "run_id",
        "created_at",
        "git_commit_sha",
        "taskset_version",
        "manifest_sha256",
        "condition_fingerprint_sha256",
        "banglatau_version",
        "agent_model",
        "user_model",
        "agent_temperature",
        "user_temperature",
        "condition_id",
        "trials",
        "wall_clock_s",
        "usage",
        "cost_usd",
        "quarantine_rate",
        "quarantined_episodes",
        "quarantine_reasons",
    ):
        assert key in res
    assert res["quarantine_rate"] == 0.0
    assert res["usage"]["total_tokens"] == 0
    assert isinstance(res["wall_clock_s"], float)


def test_hallucinated_number_failure_label() -> None:
    dom = load_domain("mfs")
    task = next(t for t in dom.tasks if any(any(ch.isdigit() for ch in r) for r in t.required_outputs))
    ep = Episode(
        task=task,
        transcript=[
            {"role": "user", "content": "balance koto?"},
            {"role": "assistant", "content": "Your balance is 9999999 taka."},
        ],
        tool_calls=[],
        final_db=dom.fresh_db(),
    )
    score = score_episode(task, ep)
    assert "missing_output" in score.failure_labels
    assert "hallucinated_number" in score.failure_labels


def test_bootstrap_pass_hat_ci_bounds() -> None:
    rewards = {f"t{i}": [1, 1, 0, 1] if i % 2 == 0 else [0, 0, 1, 0] for i in range(20)}
    ci = bootstrap_pass_hat_ci(rewards, k=1, n_resamples=400, seed=42)
    assert 0.0 <= ci["ci_low"] <= ci["estimate"] <= ci["ci_high"] <= 1.0
    ci2 = bootstrap_pass_hat_ci(rewards, k=2, n_resamples=400, seed=42)
    assert 0.0 <= ci2["ci_low"] <= ci2["estimate"] <= ci2["ci_high"] <= 1.0


def test_baseline_matrix_ollama_shortcut_and_cost_estimate(capsys: Any) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.run_baseline_matrix import estimate_episode_cost_usd
    from scripts.run_baseline_matrix import main as matrix_main

    assert estimate_episode_cost_usd("ollama/qwen2.5:7b") == 0.0
    assert estimate_episode_cost_usd("openai/gpt-4o-mini") > 0.0

    rc = matrix_main(["--ollama-model", "qwen2.5:7b", "--domains", "telecom", "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert '"agent": "ollama/qwen2.5:7b"' in out
    assert '"estimated_cost_usd": 0.0' in out
    assert '"ollama_num_ctx": 16384' in out
