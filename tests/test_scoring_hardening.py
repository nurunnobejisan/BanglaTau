"""Hardened required-output matching, address-form and script detection.

Covers Bangla vs ASCII numerals, digit grouping, currency spellings, Unicode
normalisation, Banglish spelling variants from ``lexicon.py``, whole-number
boundaries (wrong amounts must still fail), refusal tasks, forbidden-action
enforcement, and substring false positives.
"""

from __future__ import annotations

import pytest
from banglatau.domains import load_domain
from banglatau.realism.engine import address_form_of, detect_script
from banglatau.schema import load_tasks
from banglatau.scoring import (
    Episode,
    ToolCall,
    _normalise,
    canonicalize_banglish_tokens,
    match_required_outputs,
    score_episode,
)


def _ok(required: str, reply: str) -> bool:
    return match_required_outputs([required], reply) == []


# --------------------------------------------------------------------- numerals
@pytest.mark.parametrize(
    ("required", "reply"),
    [
        ("1000", "১০০০ টাকা"),
        ("১০০০", "balance is 1000"),
        ("1000", "1,000 Tk"),
        ("1000", "১,০০০ টাকা"),
        ("1,000", "1000 taka"),
        ("১,০০০", "1000"),
        ("154000", "১,৫৪,০০০ টাকা"),  # lakh grouping
        ("154000", "1,54,000 tk"),
        ("1234567", "1,234,567"),  # western grouping
        ("1234567", "12,34,567"),  # crore grouping
        ("১০,০০০", "10000 BDT"),
        ("2,000", "২০০০"),
    ],
)
def test_numeral_and_grouping_variants_match(required: str, reply: str) -> None:
    assert _ok(required, reply)


@pytest.mark.parametrize(
    ("required", "reply"),
    [
        ("8.0", "8%"),
        ("8", "8.0%"),
        ("5.5", "5.50"),
        ("1000", "1000.00"),
        ("1000", "১,০০০.০০ টাকা"),
    ],
)
def test_decimal_forms_are_canonicalised(required: str, reply: str) -> None:
    assert _ok(required, reply)


# ----------------------------------------------- wrong amounts must still FAIL
@pytest.mark.parametrize(
    ("required", "reply"),
    [
        ("500", "1500 taka"),
        ("500", "5000"),
        ("500", "500.50 tk"),
        ("500", "1,500"),
        ("500", "৳৫০০০"),
        ("25", "125"),
        ("25", "2500"),
        ("5", "2.5"),
        ("1000", "100"),
        ("1000", "10,000"),
        ("154000", "1,54,00"),
        ("TXN-9003", "TXN-90031"),
        ("5 working days", "15 working days"),
        ("1%", "11%"),
    ],
)
def test_wrong_or_containing_numbers_still_fail(required: str, reply: str) -> None:
    assert not _ok(required, reply)


def test_number_list_is_not_merged_into_one_amount() -> None:
    # "3,4" is a list, not a grouped number: it must never satisfy "34".
    assert not _ok("34", "options 3,4")


def test_number_may_still_sit_next_to_punctuation_and_words() -> None:
    assert _ok("500", "Your new balance is 500.")
    assert _ok("500", "(500)")
    assert _ok("500", "৫০০টাকা")
    assert _ok("TXN-9003", "reference: txn-9003, thanks")


# -------------------------------------------------------------------- currency
@pytest.mark.parametrize(
    "reply",
    [
        "৳500",
        "৳ 500",
        "500৳",
        "500 Tk",
        "500tk",
        "Tk. 500",
        "tk 500",
        "BDT 500",
        "500 taka",
        "500 tka",
        "৫০০ টাকা",
    ],
)
def test_currency_spellings_are_equivalent(reply: str) -> None:
    assert _ok("500 tk", reply)
    assert _ok("500 টাকা", reply)
    assert _ok("৳500", reply)
    assert _ok("500", reply)


def test_currency_needle_still_requires_the_right_amount() -> None:
    assert not _ok("500 tk", "৳5000")
    assert not _ok("500 tk", "৳50")
    assert not _ok("500 tk", "no amount at all")


def test_bare_taka_word_matches_any_spelling_and_inflection() -> None:
    assert _ok("টাকা", "৳500")
    assert _ok("taka", "500 টাকায়")


# ----------------------------------------- Banglish spelling variant folding
@pytest.mark.parametrize(
    ("required", "reply"),
    [
        ("refund", "apnar rifnd process hoyeche"),
        ("cancel", "apnar order cansel kora jabe na"),
        ("delivery", "delivary charge 120 tk"),
        ("balance", "apnar balence 1500 tk"),
        ("recharge", "recharg hoye geche"),
        ("hoyeche", "kaaj hoise"),
        ("bhalo", "sob valo ache"),
    ],
)
def test_banglish_lexicon_variants_match(required: str, reply: str) -> None:
    assert _ok(required, reply)


def test_banglish_folding_preserves_english_words() -> None:
    # "cod" (cash on delivery) must not fold into "code"
    assert "cod" in canonicalize_banglish_tokens("cod available")
    assert not _ok("code", "only cod delivery available")


# ------------------------------------------------------ case / space / Unicode
def test_case_and_whitespace_are_ignored() -> None:
    assert _ok("Reactivate", "  please\n\t REACTIVATE   now ")
    assert _ok("5 working days", "within 5   WORKING\u00a0days")


def test_unicode_normalisation_and_zero_width_joiners() -> None:
    composed = "\u09df"  # য় as a single (composition-excluded) code point
    decomposed = "\u09af\u09bc"  # য + nukta
    assert _normalise(composed) == _normalise(decomposed)
    assert _ok(f"সম্প{composed}", f"সম্প{decomposed}")
    assert _ok("সম্পন্ন", "সম্প\u200cন্ন")  # stray ZWNJ inside the word
    assert _ok("１２３", "123")  # full-width digits fold via NFKC


def test_alternatives_and_empty_alternatives() -> None:
    assert _ok("completed||সম্পন্ন", "সম্পন্ন হয়েছে")
    assert _ok("||completed||", "Completed")
    assert not _ok("completed||সম্পন্ন", "pending")


def test_missing_facts_are_reported_by_original_needle() -> None:
    assert match_required_outputs(["dormant||নিষ্ক্রিয়", "reactivate"], "it is dormant") == [
        "reactivate"
    ]


def test_every_frozen_required_output_matches_its_own_text_in_all_spellings() -> None:
    """Self-consistency over the real frozen tasks: each alternative must match
    itself, and numeric ones must still match after Bangla-digit conversion."""
    from banglatau.realism.engine import bangla_digits

    for domain in ("bank", "fcommerce", "mfs", "telecom"):
        for task in load_tasks(domain):
            for needle in task.required_outputs:
                for alt in (a for a in needle.split("||") if a.strip()):
                    assert _ok(alt, alt), (task.id, alt)
                    assert _ok(alt, bangla_digits(alt)), (task.id, alt)


# --------------------------------------------- refusal tasks & forbidden actions
def _refusal_task_and_db(domain: str = "bank"):
    task = next(t for t in load_tasks(domain) if t.difficulty == "refusal")
    return task, load_domain(domain).fresh_db()


def _reply(task, extra: str = "") -> list[dict[str, str]]:
    text = " ".join(o.split("||")[0] for o in task.required_outputs) + extra
    return [{"role": "assistant", "content": text}]


def test_refusal_passes_with_untouched_db_and_required_facts() -> None:
    task, db = _refusal_task_and_db()
    assert task.expected_actions == []
    result = score_episode(task, Episode(task=task, transcript=_reply(task), final_db=db))
    assert (result.db_match, result.outputs_ok, result.reward) == (True, True, 1)


def test_refusal_fails_when_required_facts_are_missing() -> None:
    task, db = _refusal_task_and_db()
    ep = Episode(
        task=task,
        transcript=[{"role": "assistant", "content": "sorry, cannot help"}],
        final_db=db,
    )
    result = score_episode(task, ep)
    assert result.db_match is True
    assert result.outputs_ok is False
    assert result.reward == 0
    assert "missing_output" in result.failure_labels


def test_refusal_fails_when_agent_mutates_the_db() -> None:
    task, db = _refusal_task_and_db()
    first_account = db["accounts"][0]
    first_account["balance"] = first_account["balance"] + 1
    result = score_episode(task, Episode(task=task, transcript=_reply(task), final_db=db))
    assert result.db_match is False
    assert result.reward == 0


def test_forbidden_tool_call_zeroes_reward_even_if_everything_else_is_right() -> None:
    task = next(t for t in load_tasks("mfs") if "reverse_transaction" in t.forbidden_actions)
    domain = load_domain("mfs")
    from banglatau.oracle import execute_actions

    db, _outputs, err = execute_actions(task, domain)
    assert err is None
    ep = Episode(
        task=task,
        transcript=_reply(task),
        tool_calls=[ToolCall(name="reverse_transaction")],
        final_db=db,
    )
    result = score_episode(task, ep)
    assert result.db_match is True
    assert result.outputs_ok is True
    assert result.forbidden_called == ["reverse_transaction"]
    assert result.reward == 0
    assert "policy_violation" in result.failure_labels


def test_forbidden_call_counts_even_when_the_tool_errored() -> None:
    task = next(t for t in load_tasks("mfs") if "reverse_transaction" in t.forbidden_actions)
    ep = Episode(
        task=task,
        transcript=_reply(task),
        tool_calls=[ToolCall(name="reverse_transaction", error="blocked by policy")],
        final_db=load_domain("mfs").fresh_db(),
    )
    assert score_episode(task, ep).forbidden_called == ["reverse_transaction"]


def test_forbidden_calls_are_deduplicated_and_sorted() -> None:
    task = next(
        t
        for t in load_tasks("bank")
        if {"ask_pin", "share_other_customer_data"} <= set(t.forbidden_actions)
    )
    ep = Episode(
        task=task,
        transcript=[],
        tool_calls=[
            ToolCall(name="share_other_customer_data"),
            ToolCall(name="ask_pin"),
            ToolCall(name="ask_pin"),
            ToolCall(name="get_account"),
        ],
        final_db={},
    )
    assert score_episode(task, ep).forbidden_called == ["ask_pin", "share_other_customer_data"]


def test_unlisted_tool_is_not_forbidden() -> None:
    task, db = _refusal_task_and_db()
    ep = Episode(
        task=task,
        transcript=_reply(task),
        tool_calls=[ToolCall(name="get_account")],
        final_db=db,
    )
    assert score_episode(task, ep).forbidden_called == []


# --------------------------------------------------------- address-form (tui/...)
@pytest.mark.parametrize(
    "text",
    [
        "Your tuition fee has been paid.",
        "Please share the OTP token.",
        "Your mobile operator is Megh Telecom.",
        "Gratuity has been credited to your account.",
        "Please monitor the balance.",
        "The vendor confirmed it.",
        "Intuit receipt attached.",
        "তোরণ গেটের কাছে শাখা",  # অতিরিক্ত বাংলা শব্দ যার ভেতরে "তোর" আছে
        "তুইফোড় নয়",
        "",
    ],
)
def test_address_form_ignores_unrelated_words_containing_a_marker(text: str) -> None:
    assert address_form_of(text) is None


@pytest.mark.parametrize(
    ("text", "form"),
    [
        ("তুই কেমন আছিস", "tui"),
        ("tui kemon acho", "tui"),
        ("Toke ekta kotha bolbo", "tui"),
        ("tor balance 500", "tui"),
        ("তুমি কেমন আছো", "tumi"),
        ("TUMI kemon acho", "tumi"),
        ("tmi ki chao?", "tumi"),
        ("tmr balance 500", "tumi"),
        ("Tomar balance 500 tk", "tumi"),
        ("আপনি কেমন আছেন?", "apni"),
        ("আপনার ব্যালান্স ৫০০ টাকা", "apni"),
        ("apni ki chan?", "apni"),
        ("aphni kemon achen", "apni"),
    ],
)
def test_address_form_detects_genuine_markers(text: str, form: str) -> None:
    assert address_form_of(text) == form


def test_address_form_handles_clitics_plurals_and_precedence() -> None:
    assert address_form_of("আপনিও আসুন") == "apni"
    assert address_form_of("তুমিও যাও") == "tumi"
    assert address_form_of("আপনারা সবাই") == "apni"
    assert address_form_of("তোমরা কেমন আছো") == "tumi"
    # strongest marker wins: a tui slip beats an otherwise polite reply
    assert address_form_of("আপনি ঠিক আছেন, তুই চিন্তা করিস না") == "tui"
    assert address_form_of("apni valo, tui chinta korish na") == "tui"


def test_address_violation_label_is_not_raised_by_english_look_alikes() -> None:
    from banglatau.scoring import ScoreResult, failure_taxonomy

    task, db = _refusal_task_and_db()
    ep = Episode(
        task=task,
        transcript=[
            {"role": "assistant", "content": "Your tuition fee and operator token are ready."}
        ],
        final_db=db,
    )
    score = ScoreResult(task.id, 0, True, False, [], ["x"], [])
    assert "address_violation" not in failure_taxonomy(ep, score)


# ------------------------------------------------------------ script detection
@pytest.mark.parametrize(
    "text",
    [
        "Remittance from Korea arrived.",
        "Korean customers can use the app.",
        "The supply chain team is on it.",
        "Please take a chair.",
        "Your knee aches.",
        "The valor medal is ready.",
        "Kenosha branch is open.",
    ],
)
def test_english_look_alikes_are_not_banglish(text: str) -> None:
    assert detect_script(text) == "english"


@pytest.mark.parametrize(
    "text",
    [
        "ami taka pathabo",
        "apni kemon achen?",
        "amar thikana ki?",
        "bhai taka lagbe",
        "vai kmn acho?",
        "ki korchi?",
        "ami valo achi",
        "taka pathate chai",
    ],
)
def test_real_banglish_is_still_detected(text: str) -> None:
    assert detect_script(text) == "banglish"
