"""Phase 2 tests: decontamination checker (real corpus + planted violations)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import decontam as dc  # noqa: E402

PHONE = "01000000999"
NID = "1234"
DOB = "1990-01-01"
PERSONA = "Frozen Person, 30, school teacher, Bogura, calm"
INSTRUCTION = "Ask the agent for your current balance and the exact amount in taka."
HASH = "sha256:" + "a" * 64


def _roots(tmp_path: Path, instruction: str = INSTRUCTION) -> tuple[Path, Path]:
    test_domains = tmp_path / "test_domains"
    domain = test_domains / "mfs"
    domain.mkdir(parents=True)
    (domain / "db.json").write_text(
        json.dumps({"accounts": [{"phone": PHONE, "nid_last4": NID, "dob": DOB}]}),
        encoding="utf-8",
    )
    task = {
        "id": "mfs-0001",
        "domain": "mfs",
        "user": {
            "persona": PERSONA,
            "address_form": "tumi",
            "script": "bangla",
            "noise": "low",
            "instructions": instruction,
            "known_info": {"phone": PHONE, "nid_last4": NID, "dob": DOB},
        },
        "expected_actions": [],
        "required_outputs": ["exact amount"],
        "final_db_hash": HASH,
        "difficulty": "easy",
    }
    (domain / "tasks.jsonl").write_text(json.dumps(task) + "\n", encoding="utf-8")
    train = tmp_path / "train"
    (train / "tasks").mkdir(parents=True)
    return train, test_domains


def _check(train: Path, test: Path, **overrides: object) -> dc.Report:
    kwargs: dict[str, object] = {
        "word_n": 8,
        "char_n": 13,
        "char_jaccard": 0.35,
        "minhash_threshold": 0.8,
        "num_perm": 64,
        "bands": 16,
    }
    kwargs.update(overrides)
    return dc.check(train, test, **kwargs)  # type: ignore[arg-type]


def test_clean_corpus_passes(tmp_path: Path) -> None:
    train, test = _roots(tmp_path)
    (train / "tasks" / "mfs.jsonl").write_text(
        json.dumps({"user": {"instructions": "Quote the synthetic account figure please."}}) + "\n",
        encoding="utf-8",
    )
    report = _check(train, test)
    assert report.ok
    assert report.counts["entity_hits"] == 0
    assert report.counts["word_ngram_hits"] == 0


def test_detects_entity_values(tmp_path: Path) -> None:
    train, test = _roots(tmp_path)
    (train / "notes.py").write_text(
        f"phone={PHONE} nid={NID} dob={DOB} persona={PERSONA}\n", encoding="utf-8"
    )
    report = _check(train, test)
    assert not report.ok
    assert report.counts["entity_hits"] >= 3  # phone, nid/dob pair, persona


def test_detects_frozen_hash(tmp_path: Path) -> None:
    train, test = _roots(tmp_path)
    (train / "notes.md").write_text(f"reference: {HASH}\n", encoding="utf-8")
    report = _check(train, test)
    assert not report.ok
    assert report.counts["hash_hits"] == 1


def test_detects_word_ngram_overlap(tmp_path: Path) -> None:
    train, test = _roots(tmp_path)
    (train / "tasks" / "mfs.jsonl").write_text(
        json.dumps({"user": {"instructions": INSTRUCTION}}) + "\n", encoding="utf-8"
    )
    report = _check(train, test, char_jaccard=1.0, minhash_threshold=1.1)
    assert not report.ok
    assert report.counts["word_ngram_hits"] >= 1


def test_detects_char_jaccard_and_near_duplicate(tmp_path: Path) -> None:
    long_text = " ".join(
        [INSTRUCTION] + ["Please include the exact reference and every figure in your reply."] * 5
    )
    train, test = _roots(tmp_path, instruction=long_text)
    near = long_text.replace("current", "currently")
    (train / "tasks" / "mfs.jsonl").write_text(
        json.dumps({"user": {"instructions": near}}) + "\n", encoding="utf-8"
    )
    report = _check(
        train,
        test,
        word_n=64,  # disable word-8 overlap for this isolation test
        char_jaccard=0.10,
        minhash_threshold=0.60,
    )
    assert report.counts["char_jaccard_hits"] >= 1
    assert report.counts["near_duplicate_hits"] >= 1


def test_report_written_with_counts(tmp_path: Path) -> None:
    train, test = _roots(tmp_path)
    report_path = tmp_path / "DECONTAM_REPORT.md"
    json_path = tmp_path / "decontam.json"
    args = [
        "--train-root",
        str(train),
        "--test-root",
        str(test),
        "--report",
        str(report_path),
        "--json-out",
        str(json_path),
    ]
    assert dc.main(args) == 0
    text = report_path.read_text(encoding="utf-8")
    assert "Status: **PASS**" in text
    assert "train_files_scanned" in text
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["ok"] and "counts" in data


def test_real_train_corpus_is_clean() -> None:
    """The committed train artefacts must pass the same check CI runs."""
    report = _check(ROOT / "train", ROOT / "domains")
    assert report.ok, report.findings[:5]
    assert report.counts["train_instructions_scanned"] >= 2560


def test_committed_report_matches_current_run() -> None:
    report = _check(ROOT / "train", ROOT / "domains")
    text = (ROOT / "train" / "DECONTAM_REPORT.md").read_text(encoding="utf-8")
    assert f"| `entity_hits` | {report.counts['entity_hits']} |" in text
    assert f"| `train_files_scanned` | {report.counts['train_files_scanned']} |" in text


def test_generated_corpora_are_skipped_and_counted(tmp_path: Path) -> None:
    """train/data holds multi-GB generated corpora; scanning them must be skipped."""
    train, test = _roots(tmp_path)
    (train / "data").mkdir()
    (train / "data" / "general_bangla_1m.jsonl").write_text(
        json.dumps({"text": INSTRUCTION}) + "\n", encoding="utf-8"
    )

    files, skipped_generated, skipped_large = dc.scan_train_files(train)

    assert skipped_generated == 1
    assert skipped_large == 0
    assert all("data" not in p.relative_to(train).parts for p in files)
    report = _check(train, test)
    assert report.counts["train_files_skipped_generated"] == 1


def test_oversized_files_are_skipped_and_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    train, test = _roots(tmp_path)
    (train / "notes.md").write_text("x" * 2048, encoding="utf-8")
    monkeypatch.setattr(dc, "MAX_SCANNED_FILE_BYTES", 512)

    files, _, skipped_large = dc.scan_train_files(train)

    assert skipped_large == 1
    assert (train / "notes.md") not in files
    assert _check(train, test).counts["train_files_skipped_large"] == 1
