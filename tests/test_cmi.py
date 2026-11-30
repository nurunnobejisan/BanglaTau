"""Tests for word-level Code-Mixing Index (banglatau.cmi) and gold set."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest
from banglatau.cli import main as cli_main
from banglatau.cmi import CMIStats, compute_cmi, load_cmi_config, tag_tokens, tokenize
from pydantic import ValidationError

_GOLD_PATH = Path(__file__).resolve().parent / "data" / "cmi_gold.jsonl"


def _load_gold() -> list[dict[str, object]]:
    return [
        json.loads(line)
        for line in _GOLD_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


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


def test_pure_english_fcommerce_0004_gives_zero() -> None:
    text = "Ask for the status and tracking number of your order O1001."
    stats = compute_cmi(text)
    assert stats.cmi == 0.0
    assert stats.n_bn == 0
    assert stats.n_universal == 1
    assert stats.dominant == "en"


def test_pure_english_with_many_lexicon_words_gives_zero() -> None:
    text = "Check your account balance, order number, delivery address, and phone bill."
    stats = compute_cmi(text)
    assert stats.cmi == 0.0
    assert stats.n_bn == 0
    assert stats.dominant == "en"


def test_matrix_language_tie_breaks_to_en_for_latin() -> None:
    # "to" and "na" are ambiguous; 0 unambiguous bn and 0 unambiguous en -> tie -> en
    tagged = tag_tokens(tokenize("to na"))
    assert all(t.tag == "en" for t in tagged)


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
    tok_hasanta = "র\u200d্যাব"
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


@pytest.mark.parametrize(
    "code",
    [
        "O1004",
        "A1006001",
        "TXN-9008",
        "LN-3001",
        "FD-5003",
        "SKU-1002",
        "৳15000",
        "৳৫০০",
        "500tk",
        "1st",
        "2nd",
        "3rd",
    ],
)
def test_ids_codes_amounts_ordinals_are_universal(code: str) -> None:
    tokens = tokenize(code)
    assert tokens == [code]
    tagged = tag_tokens(tokens)
    assert len(tagged) == 1
    assert tagged[0].tag == "univ"


def test_500_taka_splits_number_and_word() -> None:
    tokens = tokenize("500 taka")
    assert tokens == ["500", "taka"]
    bn_tagged = tag_tokens(tokenize("kemon 500 taka"))
    assert [t.tag for t in bn_tagged] == ["bn", "univ", "bn"]
    en_tagged = tag_tokens(tokenize("confirm 500 taka"))
    assert [t.tag for t in en_tagged] == ["en", "univ", "en"]


def test_possessives_and_contractions() -> None:
    assert tokenize("bank's fee") == ["bank", "fee"]
    assert tokenize("bank’s fee") == ["bank", "fee"]
    tagged = tag_tokens(tokenize("don't check bank's fee"))
    assert all(t.tag == "en" for t in tagged)


@pytest.mark.parametrize(
    "word",
    ["refuses", "damaged", "newest", "arrived", "orders", "units", "digits", "shipped"],
)
def test_english_inflection_fallback(word: str) -> None:
    tagged = tag_tokens([word])
    assert tagged[0].tag == "en"


@pytest.mark.parametrize(
    "entity",
    [
        "Rahim",
        "Uddin",
        "Shirin",
        "Tanbazar",
        "Narayanganj",
        "Saree",
        "bKash",
        "Nagad",
        "Grameenphone",
        "Daraz",
    ],
)
def test_named_entities_are_ne(entity: str) -> None:
    tagged = tag_tokens(tokenize(entity))
    assert len(tagged) == 1
    assert tagged[0].tag == "ne"


def test_ne_excluded_from_denominator() -> None:
    s1 = compute_cmi("আমি verify")
    s2 = compute_cmi("Rahim আমি verify Narayanganj")
    assert s2.n_ne == 2
    assert s2.cmi == s1.cmi == 50.0


def test_phone_number_url_email_single_univ_token() -> None:
    tokens = tokenize("01712345678 https://example.com/a-b support@example.com")
    assert tokens == ["01712345678", "https://example.com/a-b", "support@example.com"]
    assert all(t.tag == "univ" for t in tag_tokens(tokens))


def test_script_boundary_split_bkash_bangla() -> None:
    tokens = tokenize("bKash-এ")
    assert tokens == ["bKash", "এ"]
    tagged = tag_tokens(tokens)
    assert [t.tag for t in tagged] == ["ne", "bn"]


def test_unk_counted_but_excluded_from_denominator() -> None:
    s1 = compute_cmi("আমি verify")
    s2 = compute_cmi("আমি verify zzzqqqxxx")
    assert s2.n_unknown == 1
    assert s2.cmi == s1.cmi == 50.0


def test_elongation_collapsing() -> None:
    tagged = tag_tokens(tokenize("pleeease plzzz goooood"))
    assert all(t.tag != "unk" for t in tagged)


def test_switch_point_count() -> None:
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


def test_cmistats_extra_forbid() -> None:
    stats = compute_cmi("Ask for the current balance.")
    with pytest.raises(ValidationError):
        CMIStats.model_validate({**stats.model_dump(), "extra_field": 1})


def test_config_loads_from_package_resources() -> None:
    cfg = load_cmi_config()
    assert cfg.tagger_version
    assert cfg.default_field == "user.instructions"


def test_cli_cmi_report_and_field(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_main(["cmi", "--report", "--domain", "bank"]) == 0
    out = capsys.readouterr().out
    assert "bank/bangla" in out
    assert cli_main(["cmi", "--domain", "bank", "--field", "user.persona"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["field"] == "user.persona"


# ---------------------------------------------------------------------------
# Gold set validation (tests/data/cmi_gold.jsonl)
# ---------------------------------------------------------------------------


def test_gold_set_token_accuracy_bn_en() -> None:
    rows = _load_gold()
    assert len(rows) >= 60
    correct = 0
    total = 0
    for row in rows:
        tok_objs = row["tokens"]
        assert isinstance(tok_objs, list)
        tokens = [str(item["token"]) for item in tok_objs]
        gold_labels = [str(item["label"]) for item in tok_objs]
        pred = tag_tokens(tokens)
        for p, g in zip(pred, gold_labels, strict=True):
            if g in {"bn", "en"}:
                total += 1
                if p.tag == g:
                    correct += 1
    accuracy = correct / total
    assert accuracy >= 0.90, f"gold bn/en token accuracy {accuracy:.3f} < 0.90"


def test_gold_set_cmi_invariants() -> None:
    for row in _load_gold():
        text = str(row["text"])
        cat = str(row["category"])
        stats = compute_cmi(text)
        assert 0.0 <= stats.cmi <= 50.0
        assert compute_cmi(text) == stats
        if cat in {"en_pure", "bn_pure"}:
            assert stats.cmi == 0.0, f"{row['id']} ({cat}) expected CMI=0, got {stats.cmi}"
        elif cat == "banglish_mixed":
            assert stats.cmi > 0.0, f"{row['id']} ({cat}) expected CMI>0, got {stats.cmi}"
