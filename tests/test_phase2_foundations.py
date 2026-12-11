"""Tests for Stage 3 (Phase 2 foundations): simulator/cache fixes, provenance, run-suite, taxonomy, compare, summary."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from banglatau.agent import CachedChatModel, MockAgent, ResponseCache
from banglatau.cli import main as cli_main
from banglatau.compare import compare_results, export_summary_csv, render_compare_markdown
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.leaderboard import build_leaderboard
from banglatau.realism import RealismProfile
from banglatau.runner import (
    BudgetGuard,
    RunConfig,
    run_episode,
    run_experiment,
    run_suite,
    run_trials,
)
from banglatau.scoring import Episode, score_episode
from banglatau.simulator import DONE_TOKEN, LLMUserSimulator


class _FakeUserChatModel:
    """Deterministic fake ChatModel returning dict responses with incrementing counter."""

    model_id = "fake/user"

    def __init__(self, *, none_first: bool = False) -> None:
        self.calls = 0
        self.none_first = none_first

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        self.calls += 1
        user_turns = sum(1 for m in messages if m["role"] == "assistant")
        if self.none_first and self.calls == 1:
            return {"content": None, "tool_calls": []}
        if user_turns >= 1:
            return {"content": DONE_TOKEN, "tool_calls": []}
        return {
            "content": f"bhai amar balance koto taka? (call={self.calls}, temp={temperature})",
            "tool_calls": [],
        }


# ---------------------------------------------------------------------------
# 3.1 Regression tests
# ---------------------------------------------------------------------------


def test_llm_simulator_episode_completes_end_to_end() -> None:
    dom = load_domain("bank")
    task = dom.tasks[0]
    cond = get_condition("C2")
    fake = _FakeUserChatModel()
    sim = LLMUserSimulator(model=CachedChatModel(fake))
    agent = MockAgent(mode="perfect", language=cond.user_dialogue)
    ep = run_episode(task, dom, agent, sim, cond, max_steps=10)
    assert ep.transcript[0]["role"] == "user"
    assert "call=1" in ep.transcript[0]["content"]
    assert DONE_TOKEN in ep.transcript[-1]["content"]
    assert score_episode(task, ep).reward == 1

    # None content handled gracefully without AttributeError
    sim_none = LLMUserSimulator(model=CachedChatModel(_FakeUserChatModel(none_first=True)))
    sim_none.reset(
        task, RealismProfile(script="english", address_form="apni", noise="low", seed=task.id)
    )
    assert sim_none.respond([]) == ""


def test_k_trials_at_nonzero_temp_make_k_distinct_calls_and_resume_hits_cache() -> None:
    dom = load_domain("bank")
    task = dom.tasks[0]
    cond = get_condition("C2")
    fake = _FakeUserChatModel()
    cache = ResponseCache()
    sim = LLMUserSimulator(model=CachedChatModel(fake, cache=cache), temperature=0.7)
    agent = MockAgent(mode="perfect", language=cond.user_dialogue)

    scores, _ = run_trials(task, dom, agent, sim, cond, trials=3, max_steps=10)
    assert len(scores) == 3
    assert fake.calls == 6  # 2 user turns x 3 trials (distinct inner calls!)
    assert cache.misses == 6
    assert cache.hits == 0

    # Re-running the same trials (e.g. resume) hits the cache with 0 new inner calls
    scores2, _ = run_trials(task, dom, agent, sim, cond, trials=3, max_steps=10)
    assert len(scores2) == 3
    assert fake.calls == 6
    assert cache.hits == 6


def test_cache_keys_differ_on_tools_and_temperature() -> None:
    msgs = [{"role": "user", "content": "hi"}]
    k_base = ResponseCache.key("m", msgs, tools=None, temperature=0.0, trial_index=0)
    k_temp = ResponseCache.key("m", msgs, tools=None, temperature=0.7, trial_index=0)
    k_tool = ResponseCache.key("m", msgs, tools=[{"name": "t"}], temperature=0.0, trial_index=0)
    k_trial = ResponseCache.key("m", msgs, tools=None, temperature=0.7, trial_index=1)
    assert len({k_base, k_temp, k_tool, k_trial}) == 4


# ---------------------------------------------------------------------------
# 3.2 Provenance & leaderboard validation
# ---------------------------------------------------------------------------


def test_result_provenance_and_leaderboard_rejection(tmp_path: Path) -> None:
    res = run_experiment(
        RunConfig(domain="bank", condition="C0", limit=2, trials=2),
        out=tmp_path / "ok.json",
    )
    assert res["taskset_version"] == "v1.0"
    assert res["manifest_sha256"]
    assert res["condition_fingerprint_sha256"]
    assert res["banglatau_version"]
    assert res["trials"] == 2
    assert "user_turns_cmi" in res["tasks"][next(iter(res["tasks"]))][0]["detail"]

    # Promote a copy with dry_run=False, plus two invalid copies
    valid_path = tmp_path / "real_ok.json"
    real_ok = {
        **res,
        "dry_run": False,
        "simulator_noncompliant": False,
        "host_execution_opt_in": False,
    }
    valid_path.write_text(json.dumps(real_ok), encoding="utf-8")

    stale_path = tmp_path / "stale.json"
    stale_path.write_text(
        json.dumps({**real_ok, "manifest_sha256": "sha256:bad"}), encoding="utf-8"
    )

    noncomp_path = tmp_path / "noncomp.json"
    noncomp_path.write_text(
        json.dumps({**real_ok, "simulator_noncompliant": True}), encoding="utf-8"
    )

    entries = build_leaderboard(tmp_path)
    assert len(entries) == 1
    lb = json.loads((tmp_path / "leaderboard.json").read_text(encoding="utf-8"))
    assert "v1.0" in lb["by_version"]
    assert len(lb["rejected"]) == 2


# ---------------------------------------------------------------------------
# 3.3 run-suite & resume
# ---------------------------------------------------------------------------


def test_run_suite_and_resume_with_mocks(tmp_path: Path) -> None:
    out_dir = tmp_path / "suite"
    cache_dir = tmp_path / "cache"
    summary1 = run_suite(
        agent="mock/perfect",
        user="mock/user",
        trials=1,
        domains=["bank", "mfs"],
        conditions=["C0", "C2"],
        budget_usd=5.0,
        out_dir=out_dir,
        cache_dir=cache_dir,
        limit=2,
    )
    assert len(summary1["completed"]) == 4
    assert summary1["aborted_on_budget"] is False

    # Re-running skips all 4 completed cells
    summary2 = run_suite(
        agent="mock/perfect",
        user="mock/user",
        trials=1,
        domains=["bank", "mfs"],
        conditions=["C0", "C2"],
        budget_usd=5.0,
        out_dir=out_dir,
        cache_dir=cache_dir,
        limit=2,
    )
    assert len(summary2["skipped"]) == 4
    assert len(summary2["completed"]) == 0


# ---------------------------------------------------------------------------
# 3.5 Failure taxonomy additions
# ---------------------------------------------------------------------------


def test_failure_taxonomy_new_labels() -> None:
    dom = load_domain("bank")
    task = dom.tasks[0]
    ep = Episode(
        task=task,
        transcript=[{"role": "assistant", "content": "tui ki chas?"}],
        tool_calls=[],
        final_db=dom.fresh_db(),
        expected_script="bangla",
        hit_step_limit=True,
        budget_aborted=True,
        simulator_noncompliant=True,
    )
    score = score_episode(task, ep)
    for label in (
        "address_violation",
        "wrong_language",
        "step_limit",
        "budget_abort",
        "simulator_noncompliant",
    ):
        assert label in score.failure_labels


# ---------------------------------------------------------------------------
# 3.6 & 3.7 compare & export-summary
# ---------------------------------------------------------------------------


def test_compare_and_export_summary_cli(tmp_path: Path) -> None:
    suite_dir = tmp_path / "suite"
    assert (
        cli_main(
            [
                "run-suite",
                "--domains",
                "bank,mfs",
                "--conditions",
                "C0,C1,C2,C3",
                "--trials",
                "2",
                "--limit",
                "3",
                "--out-dir",
                str(suite_dir),
            ]
        )
        == 0
    )

    cmp_out = tmp_path / "compare.json"
    assert cli_main(["compare", str(suite_dir), "--resamples", "200", "--out", str(cmp_out)]) == 0
    cmp_data = json.loads(cmp_out.read_text(encoding="utf-8"))
    assert len(cmp_data["pairs"]) == 1
    assert "C1_vs_C0" in cmp_data["pairs"][0]["overall"]["deltas"]
    assert "C3_vs_C1" in cmp_data["pairs"][0]["overall"]["deltas"]
    md = render_compare_markdown(cmp_data)
    assert "C1−C0 (95% CI)" in md

    csv_out = tmp_path / "summary.csv"
    assert cli_main(["export-summary", str(suite_dir), "--out", str(csv_out)]) == 0
    with csv_out.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 8  # 2 domains x 4 conditions
    assert "simulator_compliance" in rows[0]
    assert "mean_runtime_cmi" in rows[0]
    assert compare_results([suite_dir], n_resamples=50)["pairs"]
    assert export_summary_csv([suite_dir], out_csv=tmp_path / "s2.csv").exists()
    assert BudgetGuard(limit_usd=1.0).limit_usd == 1.0


# ---------------------------------------------------------------------------
# 429 retry & infra_error handling
# ---------------------------------------------------------------------------


def test_rate_limit_exhausted_marks_infra_error_not_agent_failure() -> None:
    from banglatau.agent import RateLimitExhausted

    class _Always429Agent:
        def reset(self, task: Any) -> None:
            pass

        def act(self, history: list[dict[str, str]]) -> Any:
            raise RateLimitExhausted("429")

    dom = load_domain("mfs")
    task = dom.tasks[0]
    cond = get_condition("C2")
    sim = LLMUserSimulator(model=CachedChatModel(_FakeUserChatModel()))
    ep = run_episode(task, dom, _Always429Agent(), sim, cond, max_steps=10)
    assert ep.infra_error is True
    assert ep.hit_step_limit is False
    score = score_episode(task, ep)
    assert score.failure_labels == ["infra_error"]


def test_litellm_429_retry_with_backoff_and_exhaustion(monkeypatch: Any, tmp_path: Path) -> None:
    import sys
    import types

    from banglatau.agent import DailyQuotaExhausted, LiteLLMModel, RateLimitExhausted

    class _Fake429(Exception):
        status_code = 429

        def __init__(self, msg: str, headers: dict[str, str] | None = None) -> None:
            super().__init__(msg)
            self.headers = headers or {}

    sleeps: list[float] = []
    calls = {"n": 0}

    def _completion(**kwargs: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise _Fake429("rate limit exceeded", headers={"Retry-After": "1.5"})
        if calls["n"] == 2:
            raise _Fake429("rate limit exceeded")
        msg = types.SimpleNamespace(content="ok", tool_calls=None)
        choice = types.SimpleNamespace(message=msg)
        return types.SimpleNamespace(choices=[choice], _hidden_params={"response_cost": 0.0})

    fake_litellm = types.SimpleNamespace(completion=_completion)
    monkeypatch.setitem(sys.modules, "litellm", fake_litellm)

    # 1. 429 -> success: Retry-After honored, cached once
    cache_dir = tmp_path / "cache_ok"
    cache = ResponseCache(cache_dir=cache_dir)
    model = LiteLLMModel("groq/test", max_retries=3, base_backoff_s=1.0, sleep_fn=sleeps.append)
    cached_model = CachedChatModel(model, cache=cache)
    out = cached_model.complete([{"role": "user", "content": "hi"}])
    assert out["content"] == "ok"
    assert model.rate_limit_count == 2
    assert sleeps[0] == 1.5
    assert len(list(cache_dir.glob("*.json"))) == 1
    # Second call hits cache with 0 new inner calls
    out2 = cached_model.complete([{"role": "user", "content": "hi"}])
    assert out2["content"] == "ok"
    assert calls["n"] == 3
    assert cache.hits == 1

    # 2. Repeated 429 -> RateLimitExhausted, nothing cached
    def _always_429(**kwargs: Any) -> Any:
        raise _Fake429("429")

    fake_litellm.completion = _always_429
    bad_cache_dir = tmp_path / "cache_bad"
    bad_cache = ResponseCache(cache_dir=bad_cache_dir)
    model2 = LiteLLMModel("groq/test", max_retries=2, base_backoff_s=0.5, sleep_fn=lambda _: None)
    cached_bad = CachedChatModel(model2, cache=bad_cache)
    try:
        cached_bad.complete([{"role": "user", "content": "hi"}])
        raise AssertionError("expected RateLimitExhausted")
    except RateLimitExhausted:
        assert model2.rate_limit_count == 3
        assert list(bad_cache_dir.glob("*.json")) == []

    # 3. Daily quota error raises DailyQuotaExhausted immediately with provider-specific hint
    daily_sleeps: list[float] = []

    def _gemini_daily_429(**kwargs: Any) -> Any:
        raise _Fake429("429 GenerateRequestsPerDayPerProjectPerModel exceeded")

    fake_litellm.completion = _gemini_daily_429
    model3 = LiteLLMModel("gemini/gemini-2.5-flash", max_retries=4, sleep_fn=daily_sleeps.append)
    try:
        model3.complete([{"role": "user", "content": "hi"}])
        raise AssertionError("expected DailyQuotaExhausted")
    except DailyQuotaExhausted as exc:
        assert daily_sleeps == []
        assert model3.rate_limit_count == 0
        assert "2 pm Dhaka time" in exc.resume_hint

    def _groq_tpd_429(**kwargs: Any) -> Any:
        raise _Fake429("rate_limit_exceeded: Limit 200000 tokens per day (TPD), Used 200000")

    fake_litellm.completion = _groq_tpd_429
    model4 = LiteLLMModel("groq/openai/gpt-oss-120b", max_retries=4, sleep_fn=daily_sleeps.append)
    try:
        model4.complete([{"role": "user", "content": "hi"}])
        raise AssertionError("expected DailyQuotaExhausted")
    except DailyQuotaExhausted as exc:
        assert daily_sleeps == []
        assert model4.rate_limit_count == 0
        assert "Groq daily quota" in exc.resume_hint

    # 4. default_max_total_wait_s reads BANGLATAU_MAX_WAIT_S and defaults to 300s
    from banglatau.agent import default_max_total_wait_s

    monkeypatch.delenv("BANGLATAU_MAX_WAIT_S", raising=False)
    assert default_max_total_wait_s() == 300.0
    monkeypatch.setenv("BANGLATAU_MAX_WAIT_S", "45")
    assert default_max_total_wait_s() == 45.0


def test_leaderboard_rejects_infra_errors_and_suite_stops_on_daily_quota(
    monkeypatch: Any, tmp_path: Path, capsys: Any
) -> None:
    from banglatau.agent import DailyQuotaExhausted

    # 1. leaderboard build rejects infra_errors > 0
    res = run_experiment(RunConfig(domain="bank", condition="C0", limit=1), out=tmp_path / "r.json")
    bad = {
        **res,
        "dry_run": False,
        "infra_errors": 1,
        "infra_error_count": 1,
        "host_execution_opt_in": False,
    }
    (tmp_path / "bad_infra.json").write_text(json.dumps(bad), encoding="utf-8")
    assert build_leaderboard(tmp_path) == []
    lb = json.loads((tmp_path / "leaderboard.json").read_text(encoding="utf-8"))
    assert lb["rejected"][0]["reason"] == "unresolved infra_errors"

    # 2. run_suite stops cleanly on DailyQuotaExhausted after finishing first cell
    suite_dir = tmp_path / "suite"
    call_count = {"n": 0}
    orig_run_exp = __import__("banglatau.runner", fromlist=["run_experiment"]).run_experiment

    def _mock_run_exp(cfg: RunConfig, out: Path | None = None, **kwargs: Any) -> dict[str, Any]:
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise DailyQuotaExhausted("daily quota")
        return orig_run_exp(cfg, out=out, **kwargs)

    monkeypatch.setattr("banglatau.runner.run_experiment", _mock_run_exp)
    summary = run_suite(
        agent="mock/perfect",
        user="mock/user",
        trials=1,
        domains=["bank"],
        conditions=["C0", "C2"],
        out_dir=suite_dir,
        limit=1,
    )
    assert summary["aborted_on_daily_quota"] is True
    assert len(summary["completed"]) == 1
    assert (suite_dir / "bank_C0.json").exists()
    captured = capsys.readouterr().out
    assert "Daily quota exhausted" in captured


def test_ollama_num_ctx_thinking_mode_and_token_warning(monkeypatch: Any) -> None:
    import types
    import warnings

    from banglatau.agent import LiteLLMModel

    try:
        LiteLLMModel("ollama_chat/qwen3.5:9b", num_ctx=4096)
    except ValueError as exc:
        assert "16384" in str(exc)
    else:
        raise AssertionError("Expected ValueError for num_ctx < 16384")

    seen_kwargs: list[dict[str, Any]] = []

    def _fake_completion(**kwargs: Any) -> Any:
        seen_kwargs.append(kwargs)
        msg = types.SimpleNamespace(content="ok", tool_calls=[])
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=msg)], _hidden_params={}
        )

    monkeypatch.setitem(
        __import__("sys").modules, "litellm", types.SimpleNamespace(completion=_fake_completion)
    )

    m = LiteLLMModel("ollama_chat/qwen3.5:9b")
    assert m.num_ctx == 16384
    assert m.thinking_mode == "off"

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        m.complete([{"role": "user", "content": "hello"}])
    assert not caught
    assert seen_kwargs[-1]["num_ctx"] == 16384
    assert seen_kwargs[-1]["reasoning_effort"] == "none"

    big_text = "x" * (16384 * 4)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        m.complete([{"role": "user", "content": big_text}])
    assert any("exceed Ollama num_ctx" in str(w.message) for w in caught)


def test_ollama_model_digest_and_runner_provenance(monkeypatch: Any, tmp_path: Path) -> None:
    import types

    from banglatau.agent import ollama_model_digest

    fake_stdout = (
        "NAME              ID              SIZE      MODIFIED\n"
        "qwen3.5:9b        abc123def456    6.6 GB    2 minutes ago\n"
    )
    monkeypatch.setattr("shutil.which", lambda name: "/usr/local/bin/ollama")
    monkeypatch.setattr("os.path.exists", lambda path: True)
    monkeypatch.setattr(
        "subprocess.run",
        lambda *a, **kw: types.SimpleNamespace(returncode=0, stdout=fake_stdout),
    )

    assert ollama_model_digest("ollama_chat/qwen3.5:9b") == "abc123def456"
    assert ollama_model_digest("gemini/gemini-2.5-flash") is None

    def _fake_completion(**kwargs: Any) -> Any:
        msg = types.SimpleNamespace(content="Done.", tool_calls=[])
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=msg)], _hidden_params={}
        )

    monkeypatch.setitem(
        __import__("sys").modules, "litellm", types.SimpleNamespace(completion=_fake_completion)
    )
    res = run_experiment(
        RunConfig(
            domain="mfs",
            condition="C0",
            agent="ollama_chat/qwen3.5:9b",
            user="mock/user",
            limit=1,
            max_steps=2,
        ),
        out=tmp_path / "ollama_res.json",
    )
    assert res["agent_model_digest"] == "abc123def456"
    assert res["thinking_mode"] == "off"
