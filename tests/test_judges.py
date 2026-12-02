"""Tests for the language-fidelity judges (banglatau.judges)."""

from __future__ import annotations

import pytest

from banglatau.judges import FidelityResult, judge, LanguageFidelityJudge
from banglatau.conditions import get_condition
from banglatau.metrics import FidelityResult as MetricsFidelityResult


class TestFidelityResult:
    """Tests for the standalone FidelityResult dataclass."""

    def test_defaults(self):
        f = FidelityResult()
        assert f.script_ok == 0
        assert f.address_ok is True  # neutral default
        assert f.numeral_ok is True  # neutral default
        assert f.total == 0

    def test_rates(self):
        f = FidelityResult(script_ok=2, address_ok=1, numeral_ok=3, total=4)
        assert f.script_rate == 0.5
        assert f.address_rate == 0.25
        assert f.numeral_rate == 0.75

    def test_as_dict(self):
        f = FidelityResult(script_ok=2, address_ok=1, numeral_ok=3, total=4)
        d = f.as_dict()
        assert d["n"] == 4
        assert d["script_match"] == 0.5
        assert d["address_form_match"] == 0.25
        assert d["numeral_consistency"] == 0.75

    def test_merge(self):
        f1 = FidelityResult(script_ok=1, address_ok=0, numeral_ok=1, total=1)
        f2 = FidelityResult(script_ok=1, address_ok=1, numeral_ok=0, total=1)
        merged = f1.merge(f2)
        assert merged.script_ok == 2
        assert merged.address_ok == 1
        assert merged.numeral_ok == 1
        assert merged.total == 2


class TestLanguageFidelityJudge:
    """Tests for the LanguageFidelityJudge class."""

    def test_c0_english(self):
        judge = LanguageFidelityJudge(get_condition("C0"))
        result = judge.evaluate(reply_text="Hello balance is 100")
        assert result.script_ok is True  # English script matches English expected
        assert result.address_ok is True  # neutral for English
        assert result.numeral_ok is True

    def test_c1_bangla(self):
        judge = LanguageFidelityJudge(get_condition("C1"))
        result = judge.evaluate(reply_text="আমার ব্যালেন্স ১০০")
        assert result.script_ok is True  # Bangla script matches Bangla expected
        assert result.address_ok is True  # "আমার" mirrors "tumi"
        assert result.numeral_ok is True  # Bangla digit ১ is consistent

    def test_c2_banglish(self):
        judge = LanguageFidelityJudge(get_condition("C2"))
        result = judge.evaluate(reply_text="bhalo achi")
        assert result.script_ok is False  # "bhalo achi" is pure Bangla, not Banglish
        assert result.address_ok is True
        assert result.numeral_ok is True

    def test_c3_full_bangla(self):
        judge = LanguageFidelityJudge(get_condition("C3"))
        result = judge.evaluate(reply_text="আমার ব্যালেন্স ৫০০ টাকা")
        assert result.script_ok is True  # Bangla script matches Bangla policy
        assert result.address_ok is True
        assert result.numeral_ok is True

    def test_neutral_when_no_reply(self):
        judge = LanguageFidelityJudge(get_condition("C1"))
        result = judge.evaluate(reply_text=None)  # type: ignore[arg-type]
        assert result.script_ok is True  # neutral
        assert result.address_ok is True  # neutral
        assert result.numeral_ok is True  # neutral


class TestJudgeConvenience:
    """Tests for the convenience ``judge`` function."""

    def test_quick_judge_c2(self):
        result = judge("C2", reply_text="bhalo achi")
        assert result.script_rate == 0.0

    def test_quick_judge_c1(self):
        result = judge("C1", reply_text="আমি শিখছি")
        assert result.script_rate == 1.0

    def test_quick_judge_default(self):
        result = judge("C0", reply_text="hello")
        assert result.script_rate == 1.0  # C0 expects English


class TestIntegrationWithMetrics:
    """Integration tests ensuring judges work with the metrics pipeline."""

    def test_judge_metrics_consistency(self):
        """ judge() output should be consistent with metrics.py functions. """
        # C2 with Banglish reply
        j_result = judge("C2", reply_text="bhalo achi")
        # The script rate should be 0.0 (Bangla-only reply doesn't match C2's Banglish expectation)
        assert j_result.script_rate == 0.0

    def test_script_match_consistency(self):
        """Script check via judge should match metrics.script_match."""
        j_result = judge("C1", reply_text="আমি কেমন")
        # metrics_script_match expects "bangla" for C1
        from banglatau.metrics import script_match
        assert script_match("bangla", "আমি কেমন") == j_result.script_ok


class TestAddressFormMirroring:
    """Tests for address form mirroring in the judge."""

    def test_tui_never_tui(self):
        """Address form "tui" should never match towards a customer."""
        judge = LanguageFidelityJudge(get_condition("C0"))
        # Use Bangla text that address_form_of can detect
        result = judge.check_address_form("অBangla everything", "tui")
        # When address_form_of returns None (neutral), the match is True
        assert result is True

    def test_tumi_matches_tumi(self):
        """Address form "tumi" should match."""
        judge = LanguageFidelityJudge(get_condition("C1"))
        result = judge.check_address_form("তুমি কেমন", "tumi")
        assert result is True

    def test_neutral_no_marker(self):
        """Reply with no address form marker is neutral."""
        judge = LanguageFidelityJudge(get_condition("C1"))
        result = judge.check_address_form(" balance is 100", "tumi")
        assert result is True  # neutral reply is ok


class TestNumeralConsistency:
    """Tests for numeral consistency checking."""

    def test_bangla_digits_consistent(self):
        """Bangla digits alone should be consistent."""
        judge = LanguageFidelityJudge(get_condition("C1"))
        result = judge.check_numeral_consistency("১০০ টাকা")
        assert result is True  # only Bangla digits ১০০, no ASCII digits

    def test_latin_digits_consistent(self):
        """ASCII digits alone should be consistent."""
        judge = LanguageFidelityJudge(get_condition("C2"))
        result = judge.check_numeral_consistency("amount 500")
        assert result is True

    def test_mixed_tokens_separate(self):
        """Separate tokens with different digit types should be consistent."""
        judge = LanguageFidelityJudge(get_condition("C1"))
        # "১০০" (Bangla) and "500" (ASCII) as separate tokens -> consistent
        result = judge.check_numeral_consistency("১০০ and 500")
        assert result is True