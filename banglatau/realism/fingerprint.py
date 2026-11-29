"""Behavioural fingerprinting of BanglaTau's language conditions.

Hashes the *observable behaviour* of the user-simulator prompts, openings,
acknowledgements, and realism lexicon rather than source file bytes, so
harmless refactors (variable renames, formatting) do not invalidate a frozen
taskset manifest.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from banglatau.realism.engine import (
    _OPENINGS_BANGLISH,
    _OPENINGS_BN,
    _OPENINGS_EN,
    BanglaRealismEngine,
    RealismProfile,
)
from banglatau.realism.lexicon import LEXICON
from banglatau.schema import Task, TaskUser
from banglatau.simulator import MockUserSimulator, build_simulator_prompt

__all__ = [
    "canonical_fingerprint_bytes",
    "condition_fingerprint",
    "condition_fingerprint_sha256",
]

_SCRIPTS = ("english", "bangla", "banglish", "mixed")
_ADDRESS_FORMS = ("tui", "tumi", "apni")
_NOISE_LEVELS = ("low", "med", "high")

_PLACEHOLDER_TASK = Task(
    id="fingerprint-0000",
    scenario_id="fingerprint-s000",
    domain="fingerprint",
    user=TaskUser(
        persona="Placeholder User",
        address_form="apni",
        script="bangla",
        noise="low",
        instructions="Placeholder instructions for condition fingerprinting.",
        known_info={"id": "0000"},
    ),
    final_db_hash="sha256:" + "0" * 64,
)


def condition_fingerprint() -> dict[str, Any]:
    """Return a canonical dict capturing the runtime language-condition behaviour."""
    engine = BanglaRealismEngine()
    prompts: dict[str, str] = {}
    constraints: dict[str, str] = {}

    for script in _SCRIPTS:
        for form in _ADDRESS_FORMS:
            for noise in _NOISE_LEVELS:
                key = f"{script}:{form}:{noise}"
                profile = RealismProfile(
                    script=script,
                    address_form=form,
                    noise=noise,
                    seed="fingerprint",
                )
                constraints[key] = engine.prompt_constraints(profile)
                prompts[key] = build_simulator_prompt(_PLACEHOLDER_TASK, profile, engine)

    mock_acks: dict[str, str] = {}
    for script in _SCRIPTS:
        sim = MockUserSimulator(engine=engine, max_turns=3)
        sim.reset(_PLACEHOLDER_TASK, RealismProfile(script=script, address_form="tumi", noise="low", seed="fp"))
        _ = sim.respond([])  # turn 1: opening
        mock_acks[script] = sim.respond([])  # turn 2: acknowledgement

    return {
        "lexicon": {k: list(v) for k, v in sorted(LEXICON.items())},
        "mock_acks": mock_acks,
        "openings": {
            "bangla": dict(sorted(_OPENINGS_BN.items())),
            "banglish": dict(sorted(_OPENINGS_BANGLISH.items())),
            "english": dict(sorted(_OPENINGS_EN.items())),
        },
        "profile_constraints": constraints,
        "simulator_prompts": prompts,
    }


def canonical_fingerprint_bytes() -> bytes:
    """Serialize ``condition_fingerprint()`` deterministically as UTF-8 bytes."""
    payload = condition_fingerprint()
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def condition_fingerprint_sha256() -> str:
    """Return ``sha256:<hex>`` of ``canonical_fingerprint_bytes()``."""
    digest = hashlib.sha256(canonical_fingerprint_bytes()).hexdigest()
    return f"sha256:{digest}"
