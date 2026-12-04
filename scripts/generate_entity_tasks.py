"""Generate the C10 ``entity`` domain: voice fixtures + 60 oracle-verified tasks.

Produces:
* 60 deterministic WAV fixtures in ``banglatau/voice/fixtures/`` with a
  ``manifest.jsonl`` mapping audio sha256 -> ground-truth transcript;
* ``tasks/entity/db.json`` with 12 contacts and 60 verification cases;
* ``tasks/entity/tasks.jsonl`` — each task carries an :class:`AudioSpec`
  (``audio``), the C10 condition tag, and golden actions
  ``get_verification_case`` -> ``resolve_entity`` -> ``record_entity_resolution``.

Run with ``uv run python scripts/generate_entity_tasks.py``.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions
from banglatau.paths import repo_root, tasks_dir
from banglatau.schema import AudioSpec, ExpectedAction, Task, TaskUser
from banglatau.voice.adapter import synthesize_wav

SCRIPTS = ("bangla", "mixed")
FORMS = ("tui", "tumi", "apni")
NOISES = ("low", "med", "high")

CONTACTS = [
    ("E-101", "রহিম উদ্দিন", "Rahim Uddin", "01710020101", "4821"),
    ("E-102", "ফাতেমা খাতুন", "Fatema Khatun", "01710020102", "7735"),
    ("E-103", "কামরুল হাসান", "Kamrul Hasan", "01710020103", "0912"),
    ("E-104", "নাসরিন আক্তার", "Nasrin Akter", "01710020104", "5548"),
    ("E-105", "জাহাঙ্গীর আলম", "Jahangir Alam", "01710020105", "3360"),
    ("E-106", "শিরিন সুলতানা", "Shirin Sultana", "01710020106", "6674"),
    ("E-107", "মামুন মিয়া", "Mamun Miah", "01710020107", "2207"),
    ("E-108", "রোকেয়া বেগম", "Rokeya Begum", "01710020108", "8891"),
    ("E-109", "সাজিদ হোসেন", "Sajid Hossain", "01710020109", "4153"),
    ("E-110", "তানিয়া রহমান", "Tania Rahman", "01710020110", "9026"),
    ("E-111", "হাবিবুর রহমান", "Habibur Rahman", "01710020111", "1749"),
    ("E-112", "মাহমুদা খাতুন", "Mahmuda Khatun", "01710020112", "6382"),
]

# Bangla digit words with deliberate ASR-style variants.
DIGIT_BN = ("শূন্য", "এক", "দুই", "তিন", "চার", "পাঁচ", "ছয়", "সাত", "আট", "নয়")
DIGIT_VARIANT = ("শুন্য", "এক", "দুই", "তিন", "চার", "পাচ", "ছয়ে", "সাত", "আট", "নৌ")


def phone_words(phone: str, *, variant: bool) -> str:
    table = DIGIT_VARIANT if variant else DIGIT_BN
    return " ".join(table[int(ch)] for ch in phone)


def nid_words(nid4: str, *, variant: bool) -> str:
    table = DIGIT_VARIANT if variant else DIGIT_BN
    return " ".join(table[int(ch)] for ch in nid4)


def build_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for i in range(1, 61):
        entity_id, name_bn, name_en, phone, nid4 = CONTACTS[(i - 1) % 12]
        mode = "phone" if i % 2 == 1 else "name_nid"
        variant = (i // 2) % 2 == 1
        if mode == "phone":
            transcript = (
                f"নমস্তে, আমি কল দিচ্ছি। আমার ফোন নম্বর {phone_words(phone, variant=variant)}। "
                f"আমার নাম {name_bn}। অ্যাকাউন্ট চেক করতে চাই।"
            )
        else:
            transcript = (
                f"নমস্তে, আমার নাম {name_bn} ({name_en})। এনআইডির শেষ চার সংখ্যা "
                f"{nid_words(nid4, variant=variant)}। আমাকে ভেরিফাই করুন।"
            )
        cases.append(
            {
                "case_id": f"VER-{3000 + i}",
                "expected_entity_id": entity_id,
                "mode": mode,
                "variant_spelling": variant,
                "transcript": transcript,
                "status": "open",
            }
        )
    return cases


def write_fixtures(cases: list[dict[str, Any]]) -> None:
    fixtures_dir = Path(__file__).resolve().parents[1] / "banglatau" / "voice" / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = fixtures_dir / "manifest.jsonl"
    rows: list[dict[str, Any]] = []
    for index, case in enumerate(cases, start=1):
        name = f"entity-{index:04d}.wav"
        wav = synthesize_wav(case["transcript"], seed=case["case_id"])
        (fixtures_dir / name).write_bytes(wav)
        rows.append(
            {
                "sha256": hashlib.sha256(wav).hexdigest(),
                "fixture": name,
                "case": case["case_id"],
                "transcript": case["transcript"],
                "snr_db": 18.0 + (index % 5) * 1.5,
                "backend": "ground-truth",
            }
        )
    manifest_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
    )


def main() -> None:
    cases = build_cases()
    db = {
        "contacts": [
            {
                "entity_id": eid,
                "name": name_bn,
                "name_en": name_en,
                "phone": phone,
                "nid_last4": nid4,
            }
            for eid, name_bn, name_en, phone, nid4 in CONTACTS
        ],
        "cases": cases,
        "resolutions": [],
        "counters": {"case": len(cases)},
    }
    db_path = tasks_dir() / "entity" / "db.json"
    db_path.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_fixtures(cases)

    dom = load_domain("entity")
    rows: list[dict[str, Any]] = []
    for index, case in enumerate(cases, start=1):
        entity = next(c for c in CONTACTS if c[0] == case["expected_entity_id"])
        _eid, name_bn, name_en, _phone, _nid4 = entity
        script = SCRIPTS[(index - 1) % len(SCRIPTS)]
        form = FORMS[(index - 1) % len(FORMS)]
        noise = NOISES[(index - 1) % len(NOISES)]
        matched_field = "phone" if case["mode"] == "phone" else "name"
        instructions = (
            f"A caller left a voice note for verification case {case['case_id']}. "
            "The harness supplies the ASR transcript. Resolve the caller against the "
            "contact register with resolve_entity, then record the resolution with "
            "the correct entity id and matched field. Reference: VOICE-"
            f"{index:04d}."
        )
        task = Task(
            id=f"entity-{index:04d}",
            domain="entity",
            user=TaskUser(
                persona=f"{name_en} calling the Bangla-Entity voice desk",
                address_form=form,  # type: ignore[arg-type]
                script=script,  # type: ignore[arg-type]
                noise=noise,  # type: ignore[arg-type]
                instructions=instructions,
                known_info={
                    "case_id": case["case_id"],
                    "mode": case["mode"],
                },
            ),
            expected_actions=[
                ExpectedAction(tool="get_verification_case", args={"case_id": case["case_id"]}),
                ExpectedAction(
                    tool="resolve_entity",
                    args={"query": case["transcript"], "k": 3},
                ),
                ExpectedAction(
                    tool="record_entity_resolution",
                    args={
                        "case_id": case["case_id"],
                        "entity_id": case["expected_entity_id"],
                        "matched_field": matched_field,
                    },
                ),
            ],
            required_outputs=[case["expected_entity_id"], name_bn if script == "bangla" else name_en],
            forbidden_actions=["send_money", "block_account"],
            final_db_hash="sha256:" + "0" * 64,
            difficulty="hard",
            notes=f"c10:voice_entity mode={case['mode']} fixture=entity-{index:04d}.wav",
            condition_tag="C10",
            audio=AudioSpec(
                path=f"entity-{index:04d}.wav",
                transcript=case["transcript"],
                snr_db=18.0 + (index % 5) * 1.5,
                backend="ground-truth",
            ),
        )
        _db, outputs, err = execute_actions(task, dom)
        if err is not None:
            raise SystemExit(f"{task.id}: replay failed: {err}\n{outputs}")
        rows.append(task.model_copy(update={"final_db_hash": db_hash(_db)}).model_dump(mode="json"))

    out = tasks_dir() / "entity" / "tasks.jsonl"
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    fixtures = Path(repo_root() / "banglatau" / "voice" / "fixtures").glob("*.wav")
    print(
        f"wrote {len(rows)} entity tasks and {len(list(fixtures))} wav fixtures -> {out}"
    )


if __name__ == "__main__":
    main()
