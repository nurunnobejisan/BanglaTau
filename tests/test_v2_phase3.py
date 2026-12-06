"""Tests for v2.0 Phase 3: C4-C6 extended conditions, regional/ASR realism, and eval/v2.0."""

from __future__ import annotations

import json

from banglatau.cli import main as cli_main
from banglatau.conditions import conditions_as_json, get_condition, list_conditions
from banglatau.realism.engine import BanglaRealismEngine, RealismProfile
from banglatau.realism.lexicon import REGIONAL_LEXICON
from banglatau.runner import _profile_for, _user_turn_compliant
from banglatau.schema import load_tasks
from banglatau.tasksets import load_manifest, verify_taskset


def test_extended_conditions_do_not_break_v1_list() -> None:
    assert [c.id for c in list_conditions()] == ["C0", "C1", "C2", "C3"]
    assert [c.id for c in list_conditions(include_extended=True)] == [
        "C0",
        "C1",
        "C2",
        "C3",
        "C4",
        "C5",
        "C6",
        "C7",
        "C8",
    ]
    assert len(json.loads(conditions_as_json(include_extended=True))) == 9

    c4 = get_condition("C4")
    assert c4.key == "bn-tools-only"
    assert c4.user_dialogue == "english"
    assert c4.tool_desc_lang == "bn"
    assert get_condition("bn-tools").id == "C4"

    c5 = get_condition("C5")
    assert c5.key == "code-switch-heavy"
    assert c5.user_dialogue == "mixed"

    c6 = get_condition("C6")
    assert c6.key == "asr-noisy-bangla"
    assert c6.bn_user_noise == "asr"


def test_asr_and_code_switch_realism_deterministic() -> None:
    eng = BanglaRealismEngine()
    assert len(REGIONAL_LEXICON) >= 10

    asr_in = "আমার অ্যাকাউন্ট ব্যালেন্স কত? আমি ২৫০০ টাকা পাঠাতে চাই।"
    asr_in2 = "আমার অ্যাকাউন্ট ব্যালেন্স কত? আমি 2500 টাকা পাঠাতে চাই।"
    out1 = eng.add_noise(asr_in2, "asr", seed="asr-1")
    out2 = eng.add_noise(asr_in2, "asr", seed="asr-1")
    assert out1 == out2
    assert "দুই হাজার পাঁচশো" in out1
    assert "?" not in out1 and "।" not in out1
    assert asr_in

    cs = eng.add_code_switch_noise("ekhon taka pathate parbo bolchi?", seed="cs-1")
    assert cs == eng.add_code_switch_noise("ekhon taka pathate parbo bolchi?", seed="cs-1")

    prof = RealismProfile(script="bangla", address_form="apni", noise="asr", seed="x")
    assert "ASR" in eng.prompt_constraints(prof)


def test_runner_profile_and_compliance_for_c4_to_c6() -> None:
    t = load_tasks("mfs")[0]
    p4 = _profile_for(t, get_condition("C4"))
    p5 = _profile_for(t, get_condition("C5"))
    p6 = _profile_for(t, get_condition("C6"))
    assert p4.script == "english"
    assert p5.script == "mixed"
    assert p6.noise == "asr"

    assert _user_turn_compliant("C4", "Please check my balance.") is True
    assert _user_turn_compliant("C5", "ভাই amar balance কতো?") is True
    assert _user_turn_compliant("C6", "আমার ব্যালান্স কতো") is True


def test_v2_manifest_and_cli_verify() -> None:
    manifest = load_manifest("v2.0")
    assert manifest["total_tasks"] == 24
    assert manifest["conditions"] == ["C0", "C1", "C2", "C3", "C4", "C5", "C6"]
    res = verify_taskset("v2.0")
    assert res["ok"] is True
    assert cli_main(["verify-taskset", "v2.0"]) == 0
    assert cli_main(["conditions", "--extended"]) == 0
