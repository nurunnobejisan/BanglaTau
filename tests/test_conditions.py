from __future__ import annotations

import json

from banglatau.conditions import conditions_as_json, get_condition, list_conditions


def test_list_conditions_six():
    conds = list_conditions()
    assert len(conds) == 6
    assert [c.id for c in conds] == ["C0", "C1", "C2", "C3", "C4", "C5"]


def test_get_condition_by_id():
    c = get_condition("C2")
    assert c.id == "C2"
    assert c.key == "banglish-user"


def test_get_condition_by_alias():
    assert get_condition("banglish").id == "C2"
    assert get_condition("bn-full").id == "C3"
    assert get_condition("english").id == "C0"
    assert get_condition("c4").id == "C4"
    assert get_condition("c5").id == "C5"


def test_get_condition_unknown():
    import pytest
    with pytest.raises(KeyError):
        get_condition("nope")


def test_conditions_as_json():
    data = json.loads(conditions_as_json())
    assert len(data) == 6
    ids = {d["id"] for d in data}
    assert ids == {"C0", "C1", "C2", "C3", "C4", "C5"}


def test_c3_policy_lang_bn():
    c = get_condition("C3")
    assert c.policy_lang == "bn"
    assert c.tool_desc_lang == "bn"
