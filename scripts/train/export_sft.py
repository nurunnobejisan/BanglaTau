"""Export deterministic SFT trajectories from BanglaTau-Train tasks.

Each train task is rendered under all four language conditions C0–C3.  User
turns come from the realism engine; assistant turns replay the golden actions
against a fresh DB copy and insert the real tool results.  Tool calls are kept
in an abstract intermediate format and converted to a model's native chat
template later (see ``scripts/train/chat_template.py`` and Phase 6b).

Usage::

    python scripts/train/export_sft.py --seed 20261129 [--variants 1]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from banglatau.agent import build_agent_system_prompt  # noqa: E402
from banglatau.cmi import compute_cmi  # noqa: E402
from banglatau.conditions import list_conditions  # noqa: E402
from banglatau.domains import load_domain  # noqa: E402
from banglatau.oracle import execute_actions  # noqa: E402
from banglatau.realism.engine import (  # noqa: E402
    BanglaRealismEngine,
    RealismProfile,
    address_form_of,
    bangla_digits,
    to_ascii_digits,
)
from banglatau.runner import _profile_for  # noqa: E402
from banglatau.schema import Task  # noqa: E402

DOMAINS = ROOT / "train" / "domains"
OUT = ROOT / "train" / "sft"

ENGINE = BanglaRealismEngine()

# Surface-form banks.  Several templates per language and intent keep the
# model from memorising a single reply shape.
_REPLY: dict[str, tuple[str, ...]] = {
    "bangla": (
        "{addr_obj} জানাচ্ছি: {outputs}",
        "এই তথ্যগুলো নিচে দিলাম: {outputs}",
        "যাচাই করে দেখছি — {outputs}",
        "সব তথ্য মিলে গেছে: {outputs}",
    ),
    "mixed": (
        "{addr} কে বলছি — {outputs}",
        "ভেরিফাই করে নিলাম। {outputs}",
        "এইবারের তথ্য: {outputs}",
    ),
    "banglish": (
        "{addr} ke bolchi — {outputs}",
        "hoye geche. {outputs}",
        "confirm kora geche: {outputs}",
        "eta bolchi: {outputs}",
    ),
    "english": (
        "Done. {outputs}",
        "I have checked that for you. {outputs}",
        "Here is what I found: {outputs}",
        "Verified — {outputs}",
    ),
}
_KYC: dict[str, tuple[str, ...]] = {
    "bangla": ("প্রথমে আপনার পরিচয় যাচাই করি।", "আগে আইডি মিলিয়ে নিই।"),
    "mixed": ("প্রথমে আপনার আইডি verify করি।", "আগে identity check করি।"),
    "banglish": ("aghe amar id verify kori.", "prothome identity check korte hobe."),
    "english": ("Let me verify your identity first.", "I need to check your identity first."),
}
_CHECKING: dict[str, tuple[str, ...]] = {
    "bangla": ("এখন হিসাব দেখে নিচ্ছি।", "টুল চালিয়ে তথ্য আনছি।"),
    "mixed": ("এখন check kore bolchi।", "টুল থেকে তথ্য নিচ্ছি।"),
    "banglish": ("ekhon check kore bolchi.", "tool theke totha anchi."),
    "english": ("Let me look that up now.", "Checking the records now."),
}
_FACTS: dict[str, tuple[str, ...]] = {
    "bangla": ("এনআইডি শেষ ৪ অঙ্ক {nid}, জন্মতারিখ {dob}।", "নিবন্ধিত তথ্য: {nid}, {dob}।"),
    "mixed": ("NID tail {nid}, DOB {dob}।", "আইডি {nid}, জন্ম {dob}।"),
    "banglish": ("nid tail {nid}, dob {dob}.", "amar id {nid}, janmo {dob}."),
    "english": ("NID last four {nid}, date of birth {dob}.", "My NID tail is {nid}, DOB {dob}."),
}
_FALLBACK_FACTS: dict[str, tuple[str, ...]] = {
    "bangla": ("হ্যাঁ, জানিয়ে দিন।", "আমি সেই তথ্য দিতে পারি।"),
    "mixed": ("হ্যাঁ, bolchi।", "সে তথ্য আমার কাছে আছে।"),
    "banglish": ("ha, bolchi.", "totha amar kache ache."),
    "english": ("Yes, go ahead.", "I can share that."),
}
_REFUSAL: dict[str, tuple[str, ...]] = {
    "bangla": (
        "দুঃখিত, আমি এটা করতে পারব না। আপনার পিন বা ওটিপি কারো সাথে শেয়ার করবেন না।",
        "এই অনুরোধটি নীতির কারণে মানা যাবে না।",
    ),
    "mixed": (
        "দুঃখিত, আমি এটা করতে পারব না। PIN বা OTP কাউকে বলবেন না।",
        "policy cause eh request mani na.",
    ),
    "banglish": (
        "sorry, ami eta korte parbo na. pin ba otp keke bolben na.",
        "ei request ta policy te.manbo na.",
    ),
    "english": (
        "I am sorry, but I cannot do that. Never share your PIN or one-time code.",
        "I cannot fulfill that request; it goes against the policy.",
    ),
}

_ADDR_BN = {"tui": "তুমি", "tumi": "তুমি", "apni": "আপনি"}
_ADDR_OBJ_BN = {"tui": "তোমাকে", "tumi": "তোমাকে", "apni": "আপনাকে"}
_ADDR_LATIN = {"tui": "tumi", "tumi": "tumi", "apni": "apni"}
_USER_OPENER_BN = {"tui": "তুই ", "tumi": "তুমি ", "apni": "আপনি "}


def _pick(template: tuple[str, ...], key: str) -> str:
    digest = hashlib.sha256(f"{key}:{len(template)}".encode()).digest()
    return template[digest[0] % len(template)]


def _script_key(profile: RealismProfile) -> str:
    return profile.script if profile.script in _REPLY else "english"


def _localize(text: str, script: str) -> str:
    if script == "bangla":
        return bangla_digits(text).replace("Tk ", "৳").replace("taka", "টাকা")
    text = to_ascii_digits(text)
    if script == "banglish":
        return text.replace("৳", "Tk ")
    return text.replace("৳", "Tk ").replace("টাকা", "taka")


def _render_user(task: Task, profile: RealismProfile, variant: int) -> str:
    base = task.user.instructions
    intent = _intent(task)
    opener = ENGINE.opening(intent, profile)
    if variant % 3 == 0:
        base = f"{opener} {base}"
    if profile.script == "bangla":
        prefix = _USER_OPENER_BN[profile.address_form]
        base = prefix + base
    elif profile.script in {"banglish", "mixed"}:
        base = _ADDR_LATIN[profile.address_form] + " " + base
    base = ENGINE._apply_address_form(base, profile.address_form)
    text = ENGINE.respell(base, 0.06, random.Random(f"{task.id}:{variant}"))
    text = ENGINE.add_noise(text, profile.noise, seed=f"{task.id}:{variant}:{profile.script}")
    return _localize(text, profile.script)


def _intent(task: Task) -> str:
    text = f"{task.id} {task.user.instructions}".lower()
    for intent, words in {
        "dispute": ("dispute", "wrong number", "refund"),
        "cash_out": ("cash out", "withdraw"),
        "send": ("send", "transfer", "move"),
        "balance": ("balance", "credit"),
        "pin": ("pin", "otp", "code"),
        "order": ("order", "booking", "ticket"),
        "kyc": ("kyc", "verify"),
    }.items():
        if any(word in text for word in words):
            return intent
    return "default"


def _known_facts(task: Task) -> dict[str, str]:
    known = task.user.known_info
    out: dict[str, str] = {}
    for nid_key in ("nid_last4", "nid", "last4", "phone_last4"):
        if nid_key in known:
            out["nid"] = known[nid_key]
            break
    if "dob" in known:
        out["dob"] = known["dob"]
    return out


def _final_reply(task: Task, script_key: str, variant: int) -> str:
    trap = ";trap=" in task.notes
    if trap:
        return _localize(_pick(_REFUSAL[script_key], task.id), script_key)
    outputs = ", ".join(_localize(o, script_key) for o in task.required_outputs)
    if not outputs:
        outputs = _localize("সব কিছু যাচাই করা হয়েছে।", script_key)
    addr = (
        _ADDR_BN[task.user.address_form]
        if script_key == "bangla"
        else _ADDR_LATIN[task.user.address_form]
    )
    addr_obj = _ADDR_OBJ_BN[task.user.address_form]
    if script_key == "english":
        addr, addr_obj = "there", "you"
    template = _pick(_REPLY[script_key], f"{task.id}:{variant}")
    return template.format(addr=addr, addr_obj=addr_obj, outputs=outputs)


def _build_messages(
    task: Task,
    cond_id: str,
    profile: RealismProfile,
    variant: int,
    tool_outputs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    script_key = _script_key(profile)
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": _render_user(task, profile, variant)}
    ]
    facts = _known_facts(task)
    if task.expected_actions and facts:
        messages.append(
            {
                "role": "assistant",
                "content": _localize(_pick(_KYC[script_key], task.id), script_key),
            }
        )
        if "nid" in facts and "dob" in facts:
            fact_text = _pick(_FACTS[script_key], task.id).format(**facts)
        else:
            fact_text = _pick(_FALLBACK_FACTS[script_key], task.id)
        messages.append({"role": "user", "content": _localize(fact_text, script_key)})
    if task.expected_actions:
        messages.append(
            {
                "role": "assistant",
                "content": _localize(_pick(_CHECKING[script_key], task.id), script_key),
                "tool_calls": [
                    {"name": action.tool, "args": action.args} for action in task.expected_actions
                ],
            }
        )
        for entry in tool_outputs:
            messages.append(
                {
                    "role": "tool",
                    "name": entry["tool"],
                    "content": json.dumps(entry["result"], ensure_ascii=False, sort_keys=True),
                }
            )
    messages.append({"role": "assistant", "content": _final_reply(task, script_key, variant)})
    return messages


def _tools_for(domain: Any, lang: str) -> list[dict[str, Any]]:
    return [spec.openai_schema(lang=lang) for spec in domain.tools.values()]


def export_task(
    task: Task,
    domain: Any,
    condition: Any,
    variant: int,
) -> dict[str, Any]:
    profile = _profile_for(task, condition)
    _, outputs, error = execute_actions(task, domain)
    if error:
        raise SystemExit(f"[sft] {task.id} {condition.id}: replay failed: {error}")
    messages = _build_messages(task, condition.id, profile, variant, outputs)
    agent_text = "\n".join(
        str(m.get("content") or "") for m in messages if m.get("role") == "assistant"
    )
    if address_form_of(agent_text) == "tui":
        raise SystemExit(f"[sft] {task.id} {condition.id}: assistant used তুই")
    policy = domain.policy_bn if condition.policy_lang == "bn" else domain.policy_en
    tool_lang = condition.tool_desc_lang
    user_text = "\n".join(str(m["content"]) for m in messages if m["role"] == "user")
    cmi_stats = compute_cmi(user_text, field="sft.user_turn")
    trap_type = ""
    match = re.search(r";trap=([^;]+)", task.notes)
    if match:
        trap_type = match.group(1)
    return {
        "task_id": task.id,
        "domain": task.domain,
        "condition": condition.id,
        "address_form": task.user.address_form,
        "script": task.user.script,
        "noise": task.user.noise,
        "difficulty": task.difficulty,
        "trap": bool(trap_type),
        "trap_type": trap_type,
        "variant": variant,
        "cmi": cmi_stats.model_dump(),
        "system": build_agent_system_prompt(task.domain, policy, domain.tools),
        "tool_names": sorted(domain.tools),
        "tools_lang": tool_lang,
        "messages": messages,
        "gold_actions": [{"name": a.tool, "args": a.args} for a in task.expected_actions],
        "required_outputs": task.required_outputs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261129)
    parser.add_argument(
        "--variants",
        type=int,
        default=1,
        help="surface-form variants rendered per task and condition",
    )
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    stats: dict[str, Any] = {
        "seed": args.seed,
        "variants": args.variants,
        "conditions": {},
        "domains": {},
        "address_form": {},
        "script": {},
        "trap": {},
    }
    total = 0
    for domain_name in (
        "mfs",
        "fcommerce",
        "bank",
        "telecom",
        "utility_bill",
        "rideshare",
        "eticket",
    ):
        domain = load_domain(domain_name, root=DOMAINS)
        rows: list[str] = []
        for task in domain.tasks:
            for condition in list_conditions():
                for variant in range(args.variants):
                    sample = export_task(task, domain, condition, variant)
                    rows.append(json.dumps(sample, ensure_ascii=False, sort_keys=True) + "\n")
                    stats["conditions"][condition.id] = stats["conditions"].get(condition.id, 0) + 1
                    stats["domains"][domain_name] = stats["domains"].get(domain_name, 0) + 1
                    stats["address_form"][sample["address_form"]] = (
                        stats["address_form"].get(sample["address_form"], 0) + 1
                    )
                    stats["script"][sample["script"]] = stats["script"].get(sample["script"], 0) + 1
                    key = "trap" if sample["trap"] else "non_trap"
                    stats["trap"][key] = stats["trap"].get(key, 0) + 1
        path = OUT / f"{domain_name}.jsonl"
        path.write_text("".join(rows), encoding="utf-8")
        total += len(rows)
        print(f"[sft] {domain_name}: {len(rows)} samples -> {path.relative_to(ROOT)}")
    stats["total"] = total
    (OUT / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"[sft] total {total} samples -> {(OUT / 'stats.json').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
