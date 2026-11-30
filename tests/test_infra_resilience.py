from __future__ import annotations

import sys
import types

import pytest
from banglatau.agent import LiteLLMModel, ServerError
from banglatau.runner import ServerError as RunnerServerError  # re-exported via import


class _FakeResponse:
    def __init__(self, content: str = "ok") -> None:
        self.choices = [types.SimpleNamespace(message=types.SimpleNamespace(content=content, tool_calls=None))]
        self._hidden_params = {"response_cost": 0.0}


def _install_fake_litellm(monkeypatch, *, failures: list[Exception]) -> list[dict]:
    calls: list[dict] = []

    def _completion(**kwargs):
        calls.append(kwargs)
        if failures:
            raise failures.pop(0)
        return _FakeResponse()

    monkeypatch.setitem(sys.modules, "litellm", types.SimpleNamespace(completion=_completion))
    return calls


def test_is_transient_server_error_classification():
    from banglatau.agent import _is_transient_server_error

    assert _is_transient_server_error(Exception("Server error '500 Internal Server Error' for url 'http://localhost:11434/api/chat'"))
    assert _is_transient_server_error(Exception('{"error":"Post \\"http://127.0.0.1:1/v1/completions\\": EOF"}'))
    assert _is_transient_server_error(Exception("connection reset by peer"))
    assert _is_transient_server_error(Exception("Service Unavailable"))
    e500 = Exception("boom")
    e500.status_code = 502
    assert _is_transient_server_error(e500)
    # not transient
    assert not _is_transient_server_error(Exception("invalid api key"))
    assert not _is_transient_server_error(Exception("429 Too Many Requests"))
    assert not _is_transient_server_error(ServerError("our own"))


def test_5xx_retried_then_succeeds(monkeypatch):
    failures = [Exception("Server error '500 Internal Server Error'")] * 2
    _install_fake_litellm(monkeypatch, failures=failures)
    sleeps: list[float] = []
    model = LiteLLMModel("test/model", max_retries=3, base_backoff_s=0.1, sleep_fn=sleeps.append)
    reply = model.complete([{"role": "user", "content": "hi"}])
    assert reply["content"] == "ok"
    assert model.server_error_count == 2
    assert len(sleeps) == 2


def test_5xx_exhausted_retries_raise_server_error(monkeypatch):
    def _always_500(**kwargs):
        raise Exception("internal server error")

    monkeypatch.setitem(sys.modules, "litellm", types.SimpleNamespace(completion=_always_500))
    model = LiteLLMModel("test/model", max_retries=2, base_backoff_s=0.1, sleep_fn=lambda _: None)
    with pytest.raises(ServerError):
        model.complete([{"role": "user", "content": "hi"}])
    assert model.server_error_count == 3  # initial + 2 retries


def test_429_still_raises_rate_limit_exhausted(monkeypatch):
    from banglatau.agent import RateLimitExhausted

    def _always_429(**kwargs):
        exc = Exception("rate limit exceeded")
        exc.status_code = 429
        raise exc

    monkeypatch.setitem(sys.modules, "litellm", types.SimpleNamespace(completion=_always_429))
    model = LiteLLMModel("test/model", max_retries=1, base_backoff_s=0.1, sleep_fn=lambda _: None)
    with pytest.raises(RateLimitExhausted):
        model.complete([{"role": "user", "content": "hi"}])


def test_run_episode_server_error_becomes_infra_error(tmp_path):
    from banglatau.conditions import get_condition
    from banglatau.domains import load_domain
    from banglatau.runner import run_episode
    from banglatau.schema import load_tasks
    from banglatau.simulator import MockUserSimulator


    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    sim = MockUserSimulator()

    class _SimAdapter:
        model = None

        def reset(self, task, profile):
            self._inner = sim
            self._inner.reset(task, profile)

        def respond(self, transcript):
            if transcript:
                raise ServerError("simulated 500 from simulator")
            return sim.respond(transcript)

    episode = run_episode(
        task, domain,
        _StubAgent(crash=True),
        _SimAdapter(),
        get_condition("C2"),
    )
    assert episode.infra_error is True


class _StubAgent:
    def __init__(self, crash: bool = False) -> None:
        self.crash = crash

    def reset(self, task):
        pass

    def act(self, history):
        if self.crash:
            raise ServerError("simulated 500")
        from banglatau.agent import AgentReply

        return AgentReply(content="hi", tool_calls=None)


def test_run_suite_continues_after_failed_cell(tmp_path, monkeypatch):
    from banglatau import runner

    real_run_experiment = runner.run_experiment
    calls: list[str] = []

    def _flaky(cfg, out=None, **kwargs):
        calls.append(cfg.domain)
        if cfg.domain == "bank":
            raise RuntimeError("simulated crash")
        return real_run_experiment(cfg, out=out, **kwargs)

    monkeypatch.setattr(runner, "run_experiment", _flaky)
    summary = runner.run_suite(
        agent="mock/perfect",
        user="mock/user",
        domains=["mfs", "bank"],
        conditions=["C2"],
        budget_usd=0,
        out_dir=tmp_path,
        dry_run=True,
    )
    # mfs ran (both cells attempted); the bank crash was recorded, not raised
    assert len(summary["failed"]) == 1
    assert "simulated crash" in summary["failed"][0]["error"]
    assert any("mfs" in c for c in summary["completed"])


def test_runner_reexports_server_error():
    assert RunnerServerError is ServerError
