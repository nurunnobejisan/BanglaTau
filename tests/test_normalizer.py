from __future__ import annotations

from banglatau.realism.normalizer import normalize_numerals_and_currency


def test_normalize_numerals_and_currency() -> None:
    assert normalize_numerals_and_currency("ফি ৩৮ টাকা") == "ফি 38 BDT"
    assert normalize_numerals_and_currency("৳3000 cash out") == "BDT3000 cash out"
    assert normalize_numerals_and_currency("500 tk") == "500 BDT"
