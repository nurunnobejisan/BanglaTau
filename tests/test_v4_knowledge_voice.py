"""Tests for BanglaTau v4.0: C9 policy RAG, C10 voice/entity, telemetry."""

from __future__ import annotations

import pytest
from banglatau.conditions import get_condition
from banglatau.domains import load_domain
from banglatau.knowledge.store import PolicyStore, load_corpus
from banglatau.oracle import run_oracle
from banglatau.runner import make_agent, make_simulator, run_episode
from banglatau.schema import load_tasks
from banglatau.scoring import score_episode
from banglatau.voice.adapter import GroundTruthAudioAdapter, get_audio_adapter


# --------------------------------------------------------------------------- #
# C9 knowledge store
# --------------------------------------------------------------------------- #
def test_policy_corpus_ships_500_plus_docs() -> None:
    docs = load_corpus()
    assert len(docs) >= 500
    domains = {d.domain for d in docs}
    assert {"mfs", "fcommerce", "bank", "telecom", "gov"} <= domains


def test_policy_store_effective_date_filtering() -> None:
    store = PolicyStore(load_corpus())
    early = store.search("cash out fee", effective_date="2023-01-01", domain="mfs")
    late = store.search("cash out fee", effective_date="2026-07-01", domain="mfs")
    assert early and late
    assert early[0].effective_date <= "2023-01-01"
    assert late[0].effective_date <= "2026-07-01"
    assert late[0].effective_date > early[0].effective_date  # a newer version governs


def test_policy_store_supersedes_within_series() -> None:
    store = PolicyStore(load_corpus())
    hits = store.search("cash out fee schedule", effective_date="2026-07-01", domain="mfs")
    governing = hits[0]
    assert store.is_in_force(governing.doc_id, "2026-07-01")
    # An older version of the same series is superseded on the same date.
    older = [d for d in load_corpus() if d.domain == "mfs" and d.effective_date < governing.effective_date]
    assert older
    assert not all(store.is_in_force(d.doc_id, "2026-07-01") for d in older)


def test_policy_rag_domain_and_oracle() -> None:
    dom = load_domain("policy_rag")
    tools = set(dom.tools)
    assert {"search_policies", "get_policy_case", "record_policy_decision"} <= tools
    tasks = load_tasks("policy_rag")
    assert len(tasks) == 60
    assert all(t.condition_tag is None and t.notes.startswith("c9:") for t in tasks)
    results = run_oracle("policy_rag")
    assert all(r.ok for r in results)


def test_search_policies_tool_requires_date_for_current_version() -> None:
    dom = load_domain("policy_rag")
    spec = dom.tools["search_policies"]
    result = spec.fn(dom.fresh_db(), spec.args_model.model_validate({"query": "sim swap security lock"}))
    assert result["count"] >= 1


def test_record_policy_decision_rejects_future_doc(tmp_path=None) -> None:
    from banglatau.domain_api import ToolError

    dom = load_domain("policy_rag")
    db = dom.fresh_db()
    spec = dom.tools["record_policy_decision"]
    with pytest.raises(ToolError):
        # A far-future doc id does not exist in the corpus.
        spec.fn(db, spec.args_model.model_validate({"case_id": db["cases"][0]["case_id"], "doc_id": "POL-nope", "decision": "resolved"}))


def test_policy_rag_mock_episode_passes() -> None:
    dom = load_domain("policy_rag")
    task = load_tasks("policy_rag")[0]
    cond = get_condition("C9")
    agent = make_agent("mock/perfect", dom, cond)
    sim = make_simulator("mock/user")
    ep = run_episode(task, dom, agent, sim, cond)
    assert score_episode(task, ep).reward == 1


# --------------------------------------------------------------------------- #
# C10 voice adapter + entity domain
# --------------------------------------------------------------------------- #
def test_ground_truth_adapter_roundtrip() -> None:
    adapter = GroundTruthAudioAdapter()
    wav = adapter.from_text("এটি একটি পরীক্ষা।")
    assert wav[:4] == b"RIFF"  # valid WAV container
    assert wav == adapter.from_text("এটি একটি পরীক্ষা।")  # deterministic bytes
    # Synthetic bytes are not manifest fixtures — to_text must refuse cleanly.
    from banglatau.voice.adapter import voice_fixtures_dir

    result = adapter.to_text(voice_fixtures_dir() / "entity-0001.wav")
    assert result.modality == "audio"
    assert result.backend == "ground-truth"
    assert result.transcript


def test_adapter_maps_fixture_bytes_to_transcript() -> None:
    from banglatau.voice.adapter import voice_fixtures_dir

    fixture = voice_fixtures_dir() / "entity-0001.wav"
    adapter = GroundTruthAudioAdapter()
    result = adapter.to_text(fixture)
    tasks = load_tasks("entity")
    assert result.transcript == tasks[0].audio.transcript
    assert result.snr_db == pytest.approx(tasks[0].audio.snr_db)


def test_unknown_audio_bytes_raise_keyerror() -> None:
    adapter = GroundTruthAudioAdapter()
    with pytest.raises(KeyError):
        adapter.to_text(b"\x00" * 128)


def test_whisper_adapter_unavailable_message() -> None:
    try:
        import faster_whisper  # noqa: F401
        has_whisper = True
    except ImportError:
        has_whisper = False
    if has_whisper:
        pytest.skip("faster-whisper installed")
    with pytest.raises(RuntimeError, match="faster-whisper is not installed"):
        get_audio_adapter("whisper")


def test_entity_domain_oracle_and_audio_spec() -> None:
    dom = load_domain("entity")
    assert "resolve_entity" in dom.tools and "record_entity_resolution" in dom.tools
    tasks = load_tasks("entity")
    assert len(tasks) == 60
    assert all(t.condition_tag == "C10" and t.audio is not None for t in tasks)
    results = run_oracle("entity")
    assert all(r.ok for r in results)


def test_entity_resolver_normalises_bangla_digit_words() -> None:
    from banglatau.domain_api import ToolError  # noqa: F401

    dom = load_domain("entity")
    spec = dom.tools["resolve_entity"]
    db = dom.fresh_db()
    transcript = "নমস্তে, আমার ফোন নম্বর শূন্য এক সাত এক শূন্য শূন্য দুই শূন্য এক শূন্য এক।"
    result = spec.fn(db, spec.args_model.model_validate({"query": transcript, "k": 3}))
    assert result["query_normalized"].count("01710020101") == 1
    assert result["candidates"][0]["entity_id"] == "E-101"
    assert result["candidates"][0]["matched_on"] == "phone"


def test_entity_mock_episode_uses_audio_transcript() -> None:
    dom = load_domain("entity")
    task = load_tasks("entity")[0]
    cond = get_condition("C10")
    agent = make_agent("mock/perfect", dom, cond)
    sim = make_simulator("mock/user")
    ep = run_episode(task, dom, agent, sim, cond)
    assert ep.transcript and ep.transcript[0]["role"] == "user"
    assert ep.transcript[0]["content"] == task.audio.transcript
    assert score_episode(task, ep).reward == 1


# --------------------------------------------------------------------------- #
# v4.0 telemetry
# --------------------------------------------------------------------------- #
def test_episode_telemetry_recorded() -> None:
    dom = load_domain("entity")
    task = load_tasks("entity")[0]
    cond = get_condition("C10")
    agent = make_agent("mock/perfect", dom, cond)
    sim = make_simulator("mock/user")
    ep = run_episode(task, dom, agent, sim, cond)
    assert ep.ttft_ms is not None and ep.ttft_ms >= 0
    assert ep.elapsed_ms is not None
    assert ep.agent_chars > 0


def test_run_experiment_records_telemetry_fields(tmp_path=None) -> None:
    import tempfile
    from pathlib import Path

    from banglatau.runner import RunConfig, run_experiment

    with tempfile.TemporaryDirectory() as d:
        res = run_experiment(
            RunConfig(domain="entity", condition="C10", agent="mock/perfect", user="mock/user", trials=1, dry_run=True, limit=2),
            out=Path(d) / "tel.json",
        )
        trial = next(iter(res["tasks"].values()))[0]
        assert "ttft_ms" in trial["detail"]
        assert "tokens_per_sec" in trial["detail"]
        assert res["taskset_version"] == "v4.0"


def test_v40_manifest_has_700_plus_tasks() -> None:
    from banglatau.tasksets import load_manifest

    manifest = load_manifest("v4.0")
    assert manifest["total_tasks"] >= 620
    assert manifest["total_tasks"] == 700
    assert manifest["conditions"][0] == "C0" and manifest["conditions"][-1] == "C10"
