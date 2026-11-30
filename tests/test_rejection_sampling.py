"""Phase 4 tests: CPU rejection logic + offline dry-run of the sampler."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import rejection_logic as rl  # noqa: E402
import rejection_sample as rs  # noqa: E402
from banglatau.schema import Task, TaskUser  # noqa: E402
from banglatau.scoring import Episode, ScoreResult, ToolCall  # noqa: E402


def _task() -> Task:
    return Task(
        id="mfs-5001",
        domain="mfs",
        user=TaskUser(
            persona="synthetic",
            address_form="tumi",
            script="mixed",
            noise="low",
            instructions="Check the balance.",
            known_info={"nid": "9001", "dob": "1982-01-02"},
        ),
        final_db_hash="sha256:" + "0" * 64,
    )


def _episode(script: str = "banglish") -> Episode:
    return Episode(
        task=_task(),
        transcript=[
            {"role": "user", "content": "ami balance check korte chai."},
            {"role": "assistant", "content": "ekhon check kore bolchi."},
            {"role": "tool", "name": "get_balance", "content": '{"balance": 800}'},
            {"role": "assistant", "content": "hoye geche. 800"},
            {"role": "user", "content": "###DONE###"},
        ],
        tool_calls=[
            ToolCall(name="get_balance", args={"phone": "01000000901"}, result={"balance": 800})
        ],
        final_db={},
        expected_script=script,
    )


def _score(reward: int = 1) -> ScoreResult:
    return ScoreResult(
        task_id="mfs-5001",
        reward=reward,
        db_match=bool(reward),
        outputs_ok=bool(reward),
        forbidden_called=[],
        missing_outputs=[],
        failure_labels=[],
    )


def test_build_plan_is_deterministic_and_capped() -> None:
    ids = [("mfs", "mfs-5001"), ("bank", "bank-5001")]
    a = rl.build_plan(ids, ["C0", "C1"], 2, max_episodes=5)
    b = rl.build_plan(ids, ["C0", "C1"], 2, max_episodes=5)
    assert [item.key for item in a] == [item.key for item in b]
    assert len(a) == 5
    assert a[0].key == "mfs-5001:C0:0"
    assert all(item.task_id.startswith(("mfs-", "bank-")) for item in a)


def test_evaluate_accepts_gold_and_labels_failures() -> None:
    ep = _episode()
    ok, labels = rl.evaluate(
        ep, _score(), condition_id="C2", expected_script="banglish", expected_form="tumi"
    )
    assert ok and labels == []
    bad = _episode()
    bad.transcript[1]["content"] = "Dear customer, please wait."
    bad.transcript[-2]["content"] = "Hello. Done."
    ok, labels = rl.evaluate(
        bad, _score(0), condition_id="C2", expected_script="banglish", expected_form="tumi"
    )
    assert not ok and "wrong_language" in labels and "reward_0" in labels

    bad2 = _episode()
    bad2.transcript[-2]["content"] = "তুই জানতে পারবি ৮০০"
    ok, labels = rl.evaluate(
        bad2, _score(), condition_id="C2", expected_script="banglish", expected_form="tumi"
    )
    assert not ok and "address_form_mismatch" in labels


def test_episode_compliance() -> None:
    assert rl.episode_compliance("C2", _episode()) == 1.0
    ep = _episode()
    ep.transcript[0]["content"] = "Hello, what is my balance?"
    assert rl.episode_compliance("C2", ep) == 0.0


def test_transcript_to_messages_merges_tool_calls() -> None:
    messages = rl.transcript_to_messages(_episode())
    assert [m["role"] for m in messages] == ["user", "assistant", "tool", "assistant", "user"]
    assert messages[1]["tool_calls"] == [{"name": "get_balance", "args": {"phone": "01000000901"}}]


def test_dry_run_pipeline_and_resume(tmp_path: Path, capsys: object) -> None:
    out = tmp_path / "rejection"
    argv = [
        "--dry-run",
        "--samples",
        "1",
        "--max-episodes",
        "2",
        "--limit-tasks",
        "1",
        "--domains",
        "mfs",
        "--conditions",
        "C2",
        "--out-dir",
        str(out),
    ]
    assert rs.main(argv) == 0
    first = json.loads((out / "accepted.jsonl").read_text().splitlines()[0])
    assert first["accepted"] and first["reward"] == 1
    assert first["task_id"].startswith("mfs-5")
    assert (out / "progress.jsonl").exists()
    assert rs.main(argv) == 0
    assert (out / "accepted.jsonl").read_text() == json.dumps(
        first, ensure_ascii=False, sort_keys=True
    ) + "\n"


def test_real_mode_rejects_nonlocal_model() -> None:
    try:
        rs.main(["--agent", "gpt-4o", "--user", "hosted_vllm/sim", "--max-episodes", "1"])
    except SystemExit as exc:
        assert "locally served" in str(exc)
    else:
        raise AssertionError("non-local model id was accepted")
