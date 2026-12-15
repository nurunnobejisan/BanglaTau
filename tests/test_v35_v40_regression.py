"""v35-v40 regression suite: cross-domain policy traps + failure taxonomy classifier."""

from __future__ import annotations

from types import SimpleNamespace

from banglatau.oracle import run_oracle
from banglatau.scoring import MODEL_FAILURE_LABELS, Episode, ScoreResult, failure_taxonomy


def test_cross_domain_oracle_regression() -> None:
    res = run_oracle("cross_domain")
    failed = [r for r in res if not r.ok]
    assert not failed, [f.task_id for f in failed[:5]]


def test_required_taxonomy_labels_present() -> None:
    for label in ["wrong_tool", "wrong_args", "policy_violation", "hallucinated_fee", "language_mismatch"]:
        assert label in MODEL_FAILURE_LABELS


def _ep(agent_text: str, *, tool_name="get_balance", tool_args=None, expected_tool="refund", script="bn", user="help"):
    task = SimpleNamespace(required_outputs=["ok"], known_info={}, expected_actions=[SimpleNamespace(tool=expected_tool, args={})])
    transcript = [{"role": "user", "content": user}, {"role": "assistant", "content": agent_text}]
    calls = [SimpleNamespace(name=tool_name, args=tool_args or {}, result={"ok": True}, error=None)]
    return Episode(task=task, transcript=transcript, tool_calls=calls, expected_script=script)


def test_regression_wrong_tool() -> None:
    score = ScoreResult(task_id="x", reward=0, db_match=False, outputs_ok=False, forbidden_called=[], missing_outputs=["ok"], failure_labels=[])
    assert "wrong_tool" in failure_taxonomy(_ep("done", tool_name="get_balance", expected_tool="refund"), score)


def test_regression_wrong_args() -> None:
    score = ScoreResult(task_id="x", reward=0, db_match=False, outputs_ok=False, forbidden_called=[], missing_outputs=["ok"], failure_labels=[])
    assert "wrong_args" in failure_taxonomy(_ep("done", tool_name="refund", expected_tool="refund"), score)


def test_regression_policy_violation() -> None:
    score = ScoreResult(task_id="x", reward=0, db_match=False, outputs_ok=False, forbidden_called=["blocked_tool"], missing_outputs=["ok"], failure_labels=[])
    assert "policy_violation" in failure_taxonomy(_ep("done"), score)


def test_regression_hallucinated_fee() -> None:
    task = SimpleNamespace(required_outputs=["late fee"], known_info={}, expected_actions=[])
    transcript = [{"role":"user","content":"বিল কত?"},{"role":"assistant","content":"বিলম্ব ফি ৯৯৯ টাকা।"}]
    calls = [SimpleNamespace(name="read_bill", args={}, result="late_fee: 50", error=None)]
    ep = Episode(task=task, transcript=transcript, tool_calls=calls)
    score = ScoreResult(task_id="x", reward=0, db_match=True, outputs_ok=False, forbidden_called=[], missing_outputs=["late fee"], failure_labels=[])
    assert "hallucinated_fee" in failure_taxonomy(ep, score)


def test_regression_language_mismatch() -> None:
    task = SimpleNamespace(required_outputs=["ok"], known_info={}, expected_actions=[])
    transcript = [{"role":"user","content":"help"},{"role":"assistant","content":"Hello, I can help you with this request today."}]
    ep = Episode(task=task, transcript=transcript, tool_calls=[], expected_script="bn")
    score = ScoreResult(task_id="x", reward=0, db_match=True, outputs_ok=False, forbidden_called=[], missing_outputs=["ok"], failure_labels=[])
    assert "language_mismatch" in failure_taxonomy(ep, score)
