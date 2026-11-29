"""Tests for word-level Code-Mixing Index (banglatau.cmi), backfill, and CLI."""

from __future__ import annotations

import json
import shutil
import unicodedata
from pathlib import Path

import pytest
from banglatau.cli import main as cli_main
from banglatau.cmi import compute_cmi, tag_tokens, tokenize
from banglatau.schema import CMIStats, Task, TaskMeta
from pydantic import ValidationError
from scripts.backfill_cmi import backfill_all


def test_empty_string() -> None:
    stats = compute_cmi("")
    assert stats.cmi == 0.0
    assert stats.n_tokens == 0
    assert stats.switch_points == 0
    assert stats.dominant == "none"


def test_only_punctuation_and_numbers() -> None:
    stats = compute_cmi("... 123, 456! । ॥")
    assert stats.cmi == 0.0
    assert stats.n_bn == 0
    assert stats.n_en == 0
    assert stats.n_universal == 2


def test_pure_bangla() -> None:
    stats = compute_cmi("আমি আমার অ্যাকাউন্টের ব্যালেন্স জানতে চাই।")
    assert stats.cmi == 0.0
    assert stats.n_bn > 0
    assert stats.n_en == 0
    assert stats.dominant == "bn"


def test_pure_english() -> None:
    stats = compute_cmi("Please check my current balance and send the statement.")
    assert stats.cmi == 0.0
    assert stats.n_en > 0
    assert stats.n_bn == 0
    assert stats.dominant == "en"


def test_pure_banglish_is_bn_and_zero_cmi() -> None:
    text = "amader kemon achen bhalo ekhon taka pathabo"
    tagged = tag_tokens(tokenize(text))
    assert all(t.tag == "bn" for t in tagged)
    stats = compute_cmi(text)
    assert stats.cmi == 0.0
    assert stats.n_bn == len(tagged)
    assert stats.n_en == 0
    assert stats.dominant == "bn"


def test_one_to_one_ratio_gives_50() -> None:
    stats = compute_cmi("আমি verify")
    assert stats.n_bn == 1
    assert stats.n_en == 1
    assert stats.cmi == 50.0


def test_three_to_one_ratio_gives_25() -> None:
    stats = compute_cmi("আমি এখন টাকা verify")
    assert stats.n_bn == 3
    assert stats.n_en == 1
    assert stats.cmi == 25.0


@pytest.mark.parametrize(
    "sample",
    [
        "আমি check",
        "ami amar account",
        "kemon achen please help me",
        "আমার টাকা pathiye din please",
        "01712345678 নম্বরে ৳৫০০ পাঠান",
        "xyzqwerty",
        "bKash-এ balance দেখুন",
    ],
)
def test_upper_bound_le_50(sample: str) -> None:
    stats = compute_cmi(sample)
    assert 0.0 <= stats.cmi <= 50.0


def test_hasanta_zwj_zwnj_preserved_inside_token() -> None:
    tok_hasanta = "র‍্যাব"  # includes য-ফলা with hasanta + ZWJ
    tok_zwnj = "বাংলা\u200cদেশ"
    assert tokenize(tok_hasanta) == [tok_hasanta]
    assert tokenize(tok_zwnj) == [tok_zwnj]


def test_danda_splitting() -> None:
    tokens = tokenize("আমি ভালো আছি। তুমি কেমন আছো॥")
    assert tokens == ["আমি", "ভালো", "আছি", "তুমি", "কেমন", "আছো"]


def test_bangla_digits_are_universal() -> None:
    tagged = tag_tokens(tokenize("১২৩৪৫"))
    assert len(tagged) == 1
    assert tagged[0].tag == "univ"


def test_amounts_bangla_and_tk() -> None:
    t1 = tokenize("৳৫০০")
    t2 = tokenize("500tk")
    t3 = tokenize("500 taka")
    assert t1 == ["৳৫০০"]
    assert t2 == ["500tk"]
    assert t3 == ["500", "taka"]
    assert tag_tokens(t1)[0].tag == "univ"
    assert tag_tokens(t2)[0].tag == "univ"
    tagged3 = tag_tokens(t3)
    assert tagged3[0].tag == "univ"
    assert tagged3[1].tag == "bn"


def test_phone_number_single_univ_token() -> None:
    tokens = tokenize("আমার নম্বর 01712345678")
    assert "01712345678" in tokens
    tagged = {t.token: t.tag for t in tag_tokens(tokens)}
    assert tagged["01712345678"] == "univ"


def test_url_and_email_single_univ_token() -> None:
    tokens = tokenize("visit https://example.com/help or mail support@example.com")
    assert "https://example.com/help" in tokens
    assert "support@example.com" in tokens
    tagged = {t.token: t.tag for t in tag_tokens(tokens)}
    assert tagged["https://example.com/help"] == "univ"
    assert tagged["support@example.com"] == "univ"


def test_script_boundary_split_bkash_bangla() -> None:
    tokens = tokenize("bKash-এ")
    assert tokens == ["bKash", "এ"]
    tagged = tag_tokens(tokens)
    assert tagged[0].tag == "univ"
    assert tagged[1].tag == "bn"


@pytest.mark.parametrize("brand", ["bKash", "Nagad", "Rocket", "Grameenphone", "Robi", "Daraz"])
def test_brand_entities_are_universal(brand: str) -> None:
    tagged = tag_tokens(tokenize(brand))
    assert len(tagged) == 1
    assert tagged[0].tag == "univ"


def test_ambiguous_to_resolved_both_ways_by_context() -> None:
    bn_ctx = tag_tokens(tokenize("kemon to achen"))
    en_ctx = tag_tokens(tokenize("speak to someone"))
    assert bn_ctx[1].token == "to" and bn_ctx[1].tag == "bn"
    assert en_ctx[1].token == "to" and en_ctx[1].tag == "en"


def test_ambiguous_na_resolved_both_ways_by_context() -> None:
    bn_ctx = tag_tokens(tokenize("kemon achen na"))
    en_ctx = tag_tokens(tokenize("sodium na symbol"))
    assert bn_ctx[2].token == "na" and bn_ctx[2].tag == "bn"
    assert en_ctx[1].token == "na" and en_ctx[1].tag == "en"


def test_unk_counted_but_excluded_from_denominator() -> None:
    s1 = compute_cmi("আমি verify")
    s2 = compute_cmi("আমি verify zzzqqqxxx")
    assert s2.n_unknown == 1
    assert s2.cmi == s1.cmi == 50.0


def test_elongation_collapsing() -> None:
    tagged = tag_tokens(tokenize("pleeease plzzz goooood"))
    # "pleeease" -> "please" (ambig: in lexicon + en_wordlist, resolved to en),
    # "plzzz" -> "plz" (in lexicon -> bn), "goooood" -> "good" (ambig)
    assert all(t.tag != "unk" for t in tagged)


def test_switch_point_count() -> None:
    # bn -> en -> bn -> en = 3 switch points (univ ignored)
    stats = compute_cmi("আমি 500 confirm করে verify")
    assert stats.switch_points == 3


def test_determinism_100_runs() -> None:
    text = "ami to ৳৫০০ bKash-এ pathabo please check"
    first = compute_cmi(text)
    for _ in range(99):
        assert compute_cmi(text) == first


def test_nfc_vs_nfd_identical() -> None:
    nfc = "আমি আমার অ্যাকাউন্ট দেখতে চাই।"
    nfd = unicodedata.normalize("NFD", nfc)
    assert compute_cmi(nfc) == compute_cmi(nfd)


def test_cmistats_round_trip_through_task_json_extra_forbid() -> None:
    stats = compute_cmi("Ask for the current balance.")
    task = Task(
        id="bank-9999",
        domain="bank",
        user={
            "persona": "Test User",
            "address_form": "apni",
            "script": "bangla",
            "noise": "low",
            "instructions": "Ask for the current balance.",
        },
        final_db_hash="sha256:" + "0" * 64,
        meta=TaskMeta(cmi=stats),
    )
    raw = task.model_dump_json()
    reloaded = Task.model_validate_json(raw)
    assert reloaded.meta.cmi == stats

    with pytest.raises(ValidationError):
        CMIStats.model_validate({**stats.model_dump(), "extra_field": 1})
    with pytest.raises(ValidationError):
        TaskMeta.model_validate({"cmi": stats.model_dump(), "extra_field": 1})


def test_backfill_idempotent_on_tmp_copy(tmp_path: Path) -> None:
    src = Path(__file__).resolve().parent.parent / "domains" / "bank" / "tasks.jsonl"
    dom_dir = tmp_path / "bank"
    dom_dir.mkdir()
    dst = dom_dir / "tasks.jsonl"
    shutil.copy2(src, dst)

    first = backfill_all(tmp_path)
    assert first["bank"][0] > 0
    content_after_first = dst.read_text(encoding="utf-8")

    second = backfill_all(tmp_path)
    assert second["bank"] == (first["bank"][0], False)
    assert dst.read_text(encoding="utf-8") == content_after_first


def test_cli_cmi_check_passes_and_fails_on_tamper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert cli_main(["cmi", "--check"]) == 0

    # Copy one domain to tmp_path, tamper meta.cmi, point BANGLATAU_DOMAINS there
    src = Path(__file__).resolve().parent.parent / "domains" / "bank"
    dst = tmp_path / "bank"
    shutil.copytree(src, dst)
    tasks_file = dst / "tasks.jsonl"
    lines = tasks_file.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["meta"]["cmi"]["cmi"] = 49.99
    lines[0] = json.dumps(first, ensure_ascii=False, separators=(",", ":"))
    tasks_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    monkeypatch.setenv("BANGLATAU_DOMAINS", str(tmp_path))
    assert cli_main(["cmi", "--check", "--domain", "bank"]) == 1
