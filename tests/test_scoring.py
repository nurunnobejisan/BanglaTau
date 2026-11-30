from __future__ import annotations

from banglatau.domains import load_domain
from banglatau.schema import load_tasks
from banglatau.scoring import Episode, ToolCall, match_required_outputs, score_episode


def test_match_required_outputs_simple():
    missing = match_required_outputs(["hello", "world"], "Hello WORLD")
    assert missing == []


def test_match_required_outputs_missing():
    missing = match_required_outputs(["hello", "xyz"], "hello there")
    assert missing == ["xyz"]


def test_match_required_outputs_alternatives():
    missing = match_required_outputs(["completed||সম্পন্ন"], "সম্পন্ন হয়েছে")
    assert missing == []


def test_match_required_outputs_bangla_digits():
    missing = match_required_outputs(["1000"], "১০০০ টাকা")
    assert missing == []


def test_score_episode_pass():
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    # oracle replay to get final_db
    from banglatau.oracle import execute_actions

    db, _outputs, err = execute_actions(task, domain)
    assert err is None
    episode = Episode(
        task=task,
        transcript=[
            {
                "role": "assistant",
                "content": " ".join(o.split("||")[0] for o in task.required_outputs),
            }
        ],
        tool_calls=[],
        final_db=db,
    )
    result = score_episode(task, episode)
    assert result.db_match is True
    assert result.reward == 1


def test_score_episode_db_mismatch():
    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    db = domain.fresh_db()
    db["accounts"][0]["balance"] += 1
    episode = Episode(task=task, transcript=[], tool_calls=[], final_db=db)
    result = score_episode(task, episode)
    assert result.db_match is False
    assert result.reward == 0


def test_failure_taxonomy_policy_violation():
    from banglatau.scoring import ScoreResult, failure_taxonomy

    domain = load_domain("mfs")
    task = load_tasks("mfs")[0]
    db = domain.fresh_db()
    ep = Episode(
        task=task, transcript=[], tool_calls=[ToolCall(name="reverse_transaction")], final_db=db
    )
    score = ScoreResult(
        task_id=task.id,
        reward=0,
        db_match=False,
        outputs_ok=True,
        forbidden_called=["reverse_transaction"],
        missing_outputs=[],
        failure_labels=[],
    )
    # reverse_transaction not in forbidden for this task usually; force forbidden
    task2 = task.model_copy(update={"forbidden_actions": ["reverse_transaction"]})
    ep.task = task2
    score.task_id = task2.id
    labels = failure_taxonomy(ep, score)
    assert "policy_violation" in labels
