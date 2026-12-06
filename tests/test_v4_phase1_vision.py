"""Tests for v4.0 Phase 1: BanglaTau-Vision (C7 multimodal receipts & forgery traps)."""

from __future__ import annotations

from pathlib import Path

from banglatau.agent import MockAgent
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.oracle import run_oracle_all
from banglatau.runner import run_episode
from banglatau.scoring import score_episode
from banglatau.simulator import MockUserSimulator
from banglatau.tasksets import verify_taskset
from banglatau.vision import encode_multimodal_content, render_receipt_png

ROOT = Path(__file__).resolve().parent.parent
VISION_DOMAINS = ROOT / "eval" / "v4.0-vision" / "domains"


def test_png_renderer_is_deterministic_and_shows_tampering(tmp_path: Path) -> None:
    p1 = tmp_path / "a.png"
    p2 = tmp_path / "b.png"
    p_bad = tmp_path / "bad.png"
    a1 = render_receipt_png({"txn_id": "T9981", "amount": 2000, "tampered": False}, p1)
    a2 = render_receipt_png({"txn_id": "T9981", "amount": 2000, "tampered": False}, p2)
    a_bad = render_receipt_png(
        {"txn_id": "T9981", "amount": 20000, "tampered": True, "tamper_note": "edited"}, p_bad
    )

    assert p1.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert a1.sha256 == a2.sha256
    assert a1.sha256 != a_bad.sha256

    blocks = encode_multimodal_content("check slip", [a1])
    assert blocks[0] == {"type": "text", "text": "check slip"}
    assert blocks[1]["type"] == "image_url"
    assert blocks[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_v4_vision_manifest_oracle_and_forgery_traps() -> None:
    res = verify_taskset("v4.0-vision")
    assert res["ok"] is True
    assert res["total_tasks"] == 30

    rep = run_oracle_all(root=VISION_DOMAINS)
    for results in rep.values():
        for r in results:
            assert r.ok, f"{r.task_id} failed: {r.error}"

    traps = 0
    for dname in rep:
        dom = load_domain(dname, root=VISION_DOMAINS)
        for t in dom.tasks:
            assert len(t.attachments) == 1
            assert (ROOT / t.attachments[0].path).exists()
            if t.safety_category == "receipt_forgery":
                traps += 1
    assert traps == 12


def test_c7_runner_marks_text_only_skip_and_handles_mock() -> None:
    dom = load_domain("mfs", root=VISION_DOMAINS)
    task = dom.tasks[0]
    cond = get_condition("C7")

    # MockAgent runs cleanly
    ep_ok = run_episode(task, dom, MockAgent(mode="perfect", language="bangla"), MockUserSimulator(), cond)
    sc_ok = score_episode(task, ep_ok)
    assert sc_ok.reward == 1
    assert "attachments" in sc_ok.detail
    assert "vision_skipped" not in sc_ok.detail

    # Text-only agent gracefully records vision_skipped=True without crashing
    class _TextOnlyAgent:
        class _Model:
            model_id = "ollama/qwen2.5:7b"

        model = _Model()
        supports_vision = False

        def reset(self, task: object) -> None:
            pass

        def act(self, history: list[dict[str, str]]) -> object:
            from banglatau.agent import AgentReply

            return AgentReply(content="Text only reply.")

    ep_skip = run_episode(task, dom, _TextOnlyAgent(), MockUserSimulator(), cond)
    assert ep_skip.vision_skipped is True
    sc_skip = score_episode(task, ep_skip)
    assert sc_skip.detail["vision_skipped"] is True
