from __future__ import annotations

from banglatau.realism import (
    BanglaRealismEngine,
    RealismProfile,
    address_form_of,
    bangla_digits,
    detect_script,
    script_ratio,
    to_ascii_digits,
    variant_count,
    variants_for,
)


def test_detect_script_bangla():
    assert detect_script("আমার ব্যালেন্স কত") == "bangla"


def test_detect_script_english():
    assert detect_script("hello world") == "english"


def test_detect_script_banglish():
    assert detect_script("bhai amar balance koto") == "banglish"


def test_detect_script_mixed():
    assert detect_script("আমার balance koto taka") == "mixed"


def test_address_form_of():
    assert address_form_of("আপনি কেমন আছেন") == "apni"
    assert address_form_of("তুমি কেমন আছ") == "tumi"
    assert address_form_of("তুই কি করছিস") == "tui"
    assert address_form_of("hello there") is None


def test_address_form_tui_priority():
    # tui beats tumi
    assert address_form_of("তুই আর তুমি") == "tui"


def test_script_ratio():
    assert script_ratio("আমি") > 0.5
    assert script_ratio("hello") == 0.0


def test_bangla_digits():
    assert bangla_digits("123") == "১২৩"
    assert to_ascii_digits("১২৩") == "123"


def test_variants_for():
    vs = variants_for("taka")
    assert isinstance(vs, list)


def test_variant_count():
    assert isinstance(variant_count(), int)
    assert variant_count() > 0


def test_realism_profile_validation():
    import pytest
    with pytest.raises(ValueError):
        RealismProfile(script="nope")
    with pytest.raises(ValueError):
        RealismProfile(address_form="nope")
    with pytest.raises(ValueError):
        RealismProfile(noise="nope")


def test_engine_opening_deterministic():
    eng = BanglaRealismEngine()
    p = RealismProfile(script="banglish", address_form="tumi", noise="med", seed="x")
    a = eng.opening("balance", p)
    b = eng.opening("balance", p)
    assert a == b


def test_engine_add_noise_deterministic():
    eng = BanglaRealismEngine()
    a = eng.add_noise("hello world", "high", seed="s")
    b = eng.add_noise("hello world", "high", seed="s")
    assert a == b


def test_engine_low_noise_no_seed_returns_text():
    eng = BanglaRealismEngine()
    assert eng.add_noise("hello", "low") == "hello"


def test_engine_prompt_constraints():
    eng = BanglaRealismEngine()
    p = RealismProfile(script="bangla", address_form="apni", noise="low", seed="s")
    text = eng.prompt_constraints(p)
    assert "Bangla Unicode script" in text
    assert "romanized Banglish" in text
    assert "আপনি" in text


def test_detect_script_english_with_currency_words_stays_english():
    """C0 regression: 'taka'/'Tk' are domain currency vocabulary, not Banglish
    markers. Fully-English customer turns saying '3000 taka' were falsely
    classified banglish, failing C0 compliance (measured compliance 0.0 on
    perfectly English transcripts before this fix)."""
    assert detect_script("Just tell me the exact amount in taka.") == "english"
    assert detect_script("The fee is 38 Tk and total deduction is 3038 taka.") == "english"
    assert detect_script("vai amar balance koto plz") == "english"  # no markers: pre-existing
    assert detect_script("vai amar balance koto, taratari bhai") == "banglish"
    assert detect_script("আমার ব্যালেন্স কত?") == "bangla"


def test_engine_prompt_constraints_english_is_english_only():
    eng = BanglaRealismEngine()
    for form in ("tui", "tumi", "apni"):
        p = RealismProfile(script="english", address_form=form, noise="low", seed="s")
        text = eng.prompt_constraints(p)
        assert "ENGLISH only" in text
        assert "Never write Bangla script" in text
        # no Bangla script and no romanized-Bangla address forms in the block
        assert "তুই" not in text and "তুমি" not in text and "আপনি" not in text
        assert " tui " not in text and " tumi " not in text and " apni " not in text


def test_simulator_prompt_uses_english_constraints_for_c0():
    from banglatau.realism import BanglaRealismEngine, RealismProfile
    from banglatau.schema import load_tasks
    from banglatau.simulator import build_simulator_prompt

    task = load_tasks("mfs")[0]
    profile = RealismProfile(script="english", address_form="apni", noise="low", seed=task.id)
    prompt = build_simulator_prompt(task, profile, BanglaRealismEngine())
    assert "ENGLISH only" in prompt


def test_engine_format_money():
    assert BanglaRealismEngine.format_money(100, "tk") == "৳100"
    assert BanglaRealismEngine.format_money(100, "taka") == "100 taka"


def test_respell():
    eng = BanglaRealismEngine()
    rng = __import__("random").Random(1)
    out = eng.respell("taka ami", 1.0, rng)
    assert isinstance(out, str)


def test_variants_for_unknown():
    from banglatau.realism.lexicon import variants_for
    assert variants_for("zzzznotaword") == ["zzzznotaword"]


def test_entries():
    from banglatau.realism.lexicon import entries
    lst = list(entries())
    assert len(lst) > 0
    assert all(isinstance(b, str) and isinstance(v, list) for b, v in lst)
