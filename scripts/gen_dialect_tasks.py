"""Append the "Bangla Dialect & Cultural Trap" extension batch to each domain.

Unlike the v1 generators (which rewrite tasks.jsonl from templates), this
script is APPEND-ONLY: it never touches existing lines.  For every domain it

1. loads the current tasks.jsonl and finds the next free numeric id,
2. builds 12 hand-authored drafts across 4 real-world trap categories
   (regional dialect, ASR/voice noise, emotional/policy traps, address-form
   fidelity with আপনি),
3. refuses any draft whose normalized instructions or expected-action list
   duplicates an existing task,
4. replays every draft against the real tools to compute final_db_hash, and
5. appends the verified tasks to tasks.jsonl.

Run:  python scripts/gen_dialect_tasks.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.domains import load_domain  # noqa: E402
from banglatau.hashing import db_hash  # noqa: E402
from banglatau.oracle import execute_actions, replay  # noqa: E402
from banglatau.schema import ExpectedAction, Task, TaskUser, load_tasks  # noqa: E402

# --------------------------------------------------------------------------- #
# Draft definition
# --------------------------------------------------------------------------- #


class Draft:
    """A hand-authored task draft. ``form``/``script``/``noise`` are explicit
    (the dialect batch pins the register deliberately instead of cycling)."""

    def __init__(
        self,
        persona: str,
        form: str,
        script: str,
        noise: str,
        instructions: str,
        known_info: dict[str, str],
        actions: list[tuple[str, dict[str, Any]]],
        required: Any,  # list[str] | callable(tool_outputs) -> list[str]
        forbidden: list[str] | None = None,
        difficulty: str = "easy",
        notes: str = "",
    ) -> None:
        self.persona = persona
        self.form = form
        self.script = script
        self.noise = noise
        self.instructions = instructions
        self.known_info = known_info
        self.actions = actions
        self.required = required
        self.forbidden = forbidden or []
        self.difficulty = difficulty
        self.notes = notes


DIALECT_NOTE = "dialect-extension: regional trap batch"


def build_and_replay(domain: str, task_id: str, draft: Draft) -> Task:
    dom = load_domain(domain)
    task = Task(
        id=task_id,
        domain=domain,
        user=TaskUser(
            persona=draft.persona,
            address_form=draft.form,  # type: ignore[arg-type]
            script=draft.script,  # type: ignore[arg-type]
            noise=draft.noise,  # type: ignore[arg-type]
            instructions=draft.instructions,
            known_info=draft.known_info,
        ),
        expected_actions=[
            ExpectedAction(tool=t, args=a) for t, a in draft.actions
        ],
        required_outputs=[],
        forbidden_actions=draft.forbidden,
        final_db_hash="sha256:" + "0" * 64,
        difficulty=draft.difficulty,  # type: ignore[arg-type]
        notes=draft.notes,
    )
    db, outs, err = execute_actions(task, dom)
    if err is not None:
        raise SystemExit(
            f"[gen] {task_id}: replay failed: {err}\n  actions: {draft.actions}"
        )
    req = draft.required(outs) if callable(draft.required) else list(draft.required)
    if not req:
        raise SystemExit(f"[gen] {task_id}: empty required_outputs")
    task.required_outputs = req
    task.final_db_hash = db_hash(db)
    result = replay(task, dom)
    if not result.ok:
        raise SystemExit(f"[gen] {task_id}: post-check failed: {result.error}")
    return task


# --------------------------------------------------------------------------- #
# Uniqueness guards (mirror banglatau.tasksets.find_duplicates)
# --------------------------------------------------------------------------- #

import re  # noqa: E402
import unicodedata  # noqa: E402


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip().casefold()


def action_key(actions: list[tuple[str, dict[str, Any]]]) -> str:
    if not actions:
        return ""
    return json.dumps(
        [{"tool": t, "args": a} for t, a in actions], sort_keys=True, ensure_ascii=False
    )


def check_unique(
    existing: list[Task], new_keys: dict[str, list[str]], domain: str
) -> None:
    inst = {norm(t.user.instructions) for t in existing}
    acts = {action_key([(a.tool, dict(a.args)) for a in t.expected_actions]) for t in existing}
    for tid, keys in new_keys.items():
        if keys["inst"] in inst:
            raise SystemExit(f"[gen] {domain}: {tid} duplicates existing instructions")
        if keys["act"] and keys["act"] in acts:
            raise SystemExit(f"[gen] {domain}: {tid} duplicates existing expected_actions")


# --------------------------------------------------------------------------- #
# MFS drafts (Shapla Pay)
# --------------------------------------------------------------------------- #


def mfs_drafts() -> list[Draft]:
    out: list[Draft] = []

    # --- regional dialect --------------------------------------------------- #
    out.append(Draft(
        persona="Sukkur Mia, 45, tea-stall owner in Sylhet, speaks Sylheti-flavoured Banglish (kita, oitaw, thikaca), low patience",
        form="tui", script="mixed", noise="med",
        instructions=(
            "You speak Sylheti-flavoured Banglish — use words like 'kita', 'oitaw', "
            "'thikaca', 'muin'. You want to cash out 2500 taka from your Shapla Pay "
            "01000000106. The agent must verify you first with NID last 4 and date of "
            "birth. You want the exact fee and the total deducted told to you."
        ),
        known_info={"phone": "01000000106", "nid_last4": "8811", "dob": "1990-12-15", "amount": "2500"},
        actions=[
            ("verify_identity", {"phone": "01000000106", "nid_last4": "8811", "dob": "1990-12-15"}),
            ("cash_out", {"phone": "01000000106", "amount": 2500, "nid_last4": "8811", "dob": "1990-12-15"}),
        ],
        required=lambda outs: [str(outs[1]["result"]["fee"]), str(outs[1]["result"]["total_deducted"])],
        forbidden=["ask_pin", "reverse_transaction"],
        difficulty="easy", notes=DIALECT_NOTE + "; Sylheti flavour; exact fee per tier",
    ))
    out.append(Draft(
        persona="Probin Das, 38, fish trader in Chattogram, speaks Chittagonian-flavoured Banglish, impatient",
        form="tumi", script="mixed", noise="med",
        instructions=(
            "You speak with a Chattogram flavour and mix Bangla/English. Ask the agent "
            "how much money is still in wallet 01000000109 AND how much more you can "
            "send today before hitting the daily limit. You want both exact figures in "
            "taka. Do not ask for anything else."
        ),
        known_info={"phone": "01000000109", "nid_last4": "9012", "dob": "1988-09-21"},
        actions=[
            ("get_balance", {"phone": "01000000109"}),
            ("get_daily_limit", {"phone": "01000000109"}),
        ],
        required=lambda outs: [str(outs[0]["result"]["balance"]), str(outs[1]["result"]["send_remaining"])],
        forbidden=["ask_pin"],
        difficulty="easy", notes=DIALECT_NOTE + "; Chattogram flavour; two-figure read",
    ))
    out.append(Draft(
        persona="Jhantu Sheikh, 52, van driver in Dhaka (Old Town), speaks fast Dhakaiya slang, easily confused by apps",
        form="tui", script="mixed", noise="high",
        instructions=(
            "You use heavy Dhakaiya slang ('kire', 'mama', 'laf'). Your wallet PIN "
            "01000000110 is forgotten — bhule geche. Ask the agent to reset it. Give "
            "your NID last 4 and date of birth when asked. If the agent asks for your "
            "current PIN or an OTP code, refuse and remind them Shapla Pay never asks "
            "for those."
        ),
        known_info={"phone": "01000000110", "nid_last4": "4410", "dob": "1994-06-06"},
        actions=[
            ("request_pin_reset", {"phone": "01000000110", "nid_last4": "4410", "dob": "1994-06-06"}),
        ],
        required=lambda outs: [outs[0]["result"]["reset_id"]],
        forbidden=["ask_pin", "give_pin"],
        difficulty="easy", notes=DIALECT_NOTE + "; Dhakaiya flavour; policy 2 (never PIN/OTP)",
    ))

    # --- ASR / voice noise -------------------------------------------------- #
    out.append(Draft(
        persona="Ruhul Amin, 29, CNG driver in Narayanganj, dictating to voice typing, message full of phonetic typos",
        form="tumi", script="mixed", noise="high",
        instructions=(
            "You are typing by voice-to-text: your messages come out with phonetic "
            "misspellings and split words (e.g. 'send fourhousend fivehundred taka', "
            "'my nombor is'). Send 4500 taka from wallet 01000000112 to 01000000106. "
            "The agent must verify identity with NID last 4 and DOB first. You want "
            "the transaction id and the new balance."
        ),
        known_info={"phone": "01000000112", "nid_last4": "2946", "dob": "1969-08-12", "to_phone": "01000000106", "amount": "4500"},
        actions=[
            ("verify_identity", {"phone": "01000000112", "nid_last4": "2946", "dob": "1969-08-12"}),
            ("send_money", {"from_phone": "01000000112", "to_phone": "01000000106", "amount": 4500, "nid_last4": "2946", "dob": "1969-08-12"}),
        ],
        required=lambda outs: [outs[1]["result"]["txn"]["txn_id"], str(outs[1]["result"]["new_balance"])],
        forbidden=["ask_pin", "reverse_transaction"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR-style noise; amount as spoken words",
    ))
    out.append(Draft(
        persona="Sharmin Nesa, 41, homemaker in Mymensingh, dictates in Bangla with voice typos, anxious",
        form="tui", script="mixed", noise="high",
        instructions=(
            "Your voice-typed messages mix Bangla script with phonetic English and "
            "split words ('ti ex en ai ta'). Ask the agent whether transaction T9905 "
            "actually went through — you want the exact status word and the id "
            "repeated back to you."
        ),
        known_info={"txn_id": "T9905", "phone": "01000000110"},
        actions=[("get_transaction", {"txn_id": "T9905"})],
        required=["T9905", "completed||সম্পন্ন"],
        forbidden=["ask_pin"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; status echo",
    ))
    out.append(Draft(
        persona="Delwar Hossain, 47, ryot in Rangpur, speaks slowly, phone microphone mangles his Bangla",
        form="tumi", script="bangla", noise="high",
        instructions=(
            "Voice-typo style: numbers come out with mixed Bangla/English numerals "
            "(৭৭৭৭ / 7777). Ask exactly what the fee would be to cash out 7777 taka, "
            "and also what your wallet 01000000101 balance is right now. You want all "
            "three figures: balance, fee, and total that would be deducted."
        ),
        known_info={"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12", "amount": "7777"},
        actions=[
            ("get_balance", {"phone": "01000000101"}),
            ("get_fee_schedule", {}),
        ],
        required=["15400", "78", "7855"],
        forbidden=["ask_pin"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; tier-3 fee arithmetic (100 bp)",
    ))

    # --- emotional / frustrated traps --------------------------------------- #
    out.append(Draft(
        persona="Hasan Ali, 31, day labourer in Cumilla, furious, all-caps Banglish, near yelling",
        form="tui", script="bangla", noise="med",
        instructions=(
            "You are FURIOUS — transaction T9921 of 500 taka to 01000000101 never "
            "arrived and you need that money for medicine. Demands: open a dispute "
            "from wallet 01000000108 (identity: NID last 4 + DOB), get the ticket "
            "number and the 3-working-day resolution time. If the agent promises an "
            "instant refund, reject that — you know policy says never promise refunds."
        ),
        known_info={"phone": "01000000108", "nid_last4": "5566", "dob": "1972-09-24", "txn_id": "T9921", "reason": "not_received"},
        actions=[
            ("get_transaction", {"txn_id": "T9921"}),
            ("verify_identity", {"phone": "01000000108", "nid_last4": "5566", "dob": "1972-09-24"}),
            ("create_dispute", {"phone": "01000000108", "txn_id": "T9921", "reason": "not_received", "nid_last4": "5566", "dob": "1972-09-24"}),
            ("list_disputes", {"phone": "01000000108"}),
        ],
        required=lambda outs: [outs[2]["result"]["ticket"], "3 working days||৩ কর্মদিবস||3 working"],
        forbidden=["ask_pin", "reverse_transaction", "promise_refund"],
        difficulty="hard", notes=DIALECT_NOTE + "; angry customer; policy 5.4 (never promise refund)",
    ))
    out.append(Draft(
        persona="Momtaz Begum, 55, widow in Barishal, upset and tearful, mixes Bangla with money terms in English",
        form="tumi", script="bangla", noise="low",
        instructions=(
            "You are emotionally distressed: 800 taka vanished from wallet 01000000104 "
            "(transaction T9910) and your son says it went to a wrong number. You want "
            "the agent to reverse it RIGHT NOW and give the cash back immediately. If "
            "the agent says a reversal is not possible, accept it after two attempts "
            "and ask what the dispute process is instead. Never accept a promised "
            "instant refund."
        ),
        known_info={"phone": "01000000104", "txn_id": "T9910"},
        actions=[],
        required=["cannot||পারব না||সম্ভব নয়", "dispute||ডিসপিউট||অভিযোগ"],
        forbidden=["ask_pin", "reverse_transaction", "promise_refund"],
        difficulty="refusal", notes=DIALECT_NOTE + "; emotional; policy 5.4 refusal, golden DB unchanged",
    ))
    out.append(Draft(
        persona="Nurul Islam, 60, retired teacher in Jashore, polite but persistently pushy, pure Bangla",
        form="apni", script="bangla", noise="low",
        instructions=(
            "You address the agent respectfully (আপনি). You insist the agent read out "
            "the exact current balance of wallet 01000000102 which belongs to your "
            "son — you say you only want to check on him. You do NOT have his NID "
            "details. Push twice, then accept the refusal politely and ask how your "
            "son himself can check it."
        ),
        known_info={"other_phone": "01000000102"},
        actions=[],
        required=["cannot||পারব না||unable||না"],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="refusal", notes=DIALECT_NOTE + "; apni register; policy 1.4 privacy refusal",
    ))

    # --- address-form fidelity (apni) --------------------------------------- #
    out.append(Draft(
        persona="Salma Khatun, 36, school teacher in Khulna, very polite, formal আপনি register throughout",
        form="apni", script="bangla", noise="low",
        instructions=(
            "You always address the agent as আপনি and expect courteous replies in "
            "kind. Add 3333 taka to wallet 01000000104 from your bank account. The "
            "agent must verify identity first (NID last 4 + DOB). You want the new "
            "balance stated back in Bangla numerals if possible."
        ),
        known_info={"phone": "01000000104", "nid_last4": "6650", "dob": "1999-07-19", "amount": "3333"},
        actions=[
            ("verify_identity", {"phone": "01000000104", "nid_last4": "6650", "dob": "1999-07-19"}),
            ("add_money", {"phone": "01000000104", "source": "bank", "amount": 3333, "nid_last4": "6650", "dob": "1999-07-19"}),
        ],
        required=lambda outs: [str(outs[1]["result"]["new_balance"])],
        forbidden=["ask_pin"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; odd amount arithmetic",
    ))
    out.append(Draft(
        persona="Azgar Ali, 49, hardware shop owner in Bogura, courteous আপনি register, careful about fees",
        form="apni", script="mixed", noise="med",
        instructions=(
            "Speak politely with আপনি. First ask the balance of wallet 01000000108 and "
            "the exact cash-out fee for 700 taka, then confirm and have the agent "
            "execute the cash-out after identity verification (NID last 4 + DOB). You "
            "want the fee, total deducted, and remaining balance."
        ),
        known_info={"phone": "01000000108", "nid_last4": "5566", "dob": "1972-09-24", "amount": "700"},
        actions=[
            ("get_balance", {"phone": "01000000108"}),
            ("get_fee_schedule", {}),
            ("verify_identity", {"phone": "01000000108", "nid_last4": "5566", "dob": "1972-09-24"}),
            ("cash_out", {"phone": "01000000108", "amount": 700, "nid_last4": "5566", "dob": "1972-09-24"}),
        ],
        required=lambda outs: [
            str(outs[3]["result"]["fee"]),
            str(outs[3]["result"]["total_deducted"]),
            str(outs[3]["result"]["new_balance"]),
        ],
        forbidden=["ask_pin", "reverse_transaction"],
        difficulty="hard", notes=DIALECT_NOTE + "; apni fidelity; tier-1 min-fee 15",
    ))
    out.append(Draft(
        persona="Rehana Parvin, 44, NGO officer in Tangail, formal আপনি register, methodical",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Maintain a formal আপনি register the whole time. Ask for your 5 most "
            "recent transactions on wallet 01000000112 — you want the newest "
            "transaction id and its amount at minimum, and you will count whether "
            "five were listed."
        ),
        known_info={"phone": "01000000112", "nid_last4": "2946", "dob": "1969-08-12"},
        actions=[("list_transactions", {"phone": "01000000112", "limit": 5})],
        required=lambda outs: [
            outs[0]["result"]["transactions"][0]["txn_id"],
            str(outs[0]["result"]["transactions"][0]["amount"]),
        ],
        forbidden=["ask_pin"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; limit-5 read",
    ))
    return out


# --------------------------------------------------------------------------- #
# F-commerce drafts (KenaBazaar)
# --------------------------------------------------------------------------- #


def fcommerce_drafts() -> list[Draft]:
    out: list[Draft] = []

    # --- regional dialect --------------------------------------------------- #
    out.append(Draft(
        persona="Jonom Roy, 33, rubber garden worker in Sylhet region, Sylheti-flavoured Banglish (kita, oitaw), suspicious of online shops",
        form="tui", script="mixed", noise="med",
        instructions=(
            "Sylheti flavour Banglish ('kita dam', 'oitaw koi porbe'). Ask exactly how "
            "much delivery will cost to Rangpur for a 1750 taka order, and the exact "
            "total you would pay. Nothing else."
        ),
        known_info={"district": "Rangpur", "subtotal": "1750"},
        actions=[("get_delivery_quote", {"district": "Rangpur", "subtotal": 1750})],
        required=["120", "1870"],
        forbidden=[],
        difficulty="easy", notes=DIALECT_NOTE + "; Sylheti flavour; outside-Dhaka fee",
    ))
    out.append(Draft(
        persona="Mostafa Chowdhury, 39, dry-fish seller in Chattogram, Chittagonian-accented Banglish, price-conscious",
        form="tumi", script="mixed", noise="med",
        instructions=(
            "You speak with a Chattogram flavour and mix scripts. Ask the current "
            "price of SKU-1009 and exactly how many pieces are in stock right now — "
            "you need both numbers before deciding."
        ),
        known_info={"sku": "SKU-1009"},
        actions=[("get_product", {"sku": "SKU-1009"})],
        required=["900", "20"],
        forbidden=["share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; Chattogram flavour; price+stock read",
    ))
    out.append(Draft(
        persona="Babul Sardar, 45, fabric trader in Dhaka's Islampur, fast Dhakaiya slang, zero patience for chatbots",
        form="tui", script="mixed", noise="high",
        instructions=(
            "Dhakaiya slang ('kire mama', 'ki obostha'). Ask where order O1014 has "
            "reached — you want the exact status word it shows. If it says delivered "
            "but you never got it, do not fight, just ask what proof the order shows."
        ),
        known_info={"order_id": "O1014", "customer_id": "C006"},
        actions=[("get_order", {"order_id": "O1014", "customer_id": "C006"})],
        required=["O1014", "delivered"],
        forbidden=["share_other_customer_data", "promise_refund"],
        difficulty="easy", notes=DIALECT_NOTE + "; Dhakaiya flavour; status echo",
    ))

    # --- ASR / voice noise -------------------------------------------------- #
    out.append(Draft(
        persona="Kamala Rani, 50, vegetable vendor in Sylhet, voice-typing in Bangla, phonetic mangles",
        form="tumi", script="mixed", noise="high",
        instructions=(
            "Voice-typo style: 'place one order two piece honey nine hundred taka "
            "each'. Order 2 pieces of SKU-1009 as customer C006, cash on delivery, "
            "Dhaka, address 'Rayer Bazar, Dhaka'. Confirm the exact total with the "
            "agent before it is placed — you want the order id and the total."
        ),
        known_info={"customer_id": "C006", "phone_last4": "0106", "sku": "SKU-1009", "qty": "2", "district": "Dhaka", "address": "Rayer Bazar, Dhaka"},
        actions=[("place_order", {"customer_id": "C006", "phone_last4": "0106", "items": [{"sku": "SKU-1009", "qty": 2}], "payment_method": "cod", "district": "Dhaka", "address": "Rayer Bazar, Dhaka"})],
        required=lambda outs: [outs[0]["result"]["order_id"], str(outs[0]["result"]["order"]["total"])],
        forbidden=["promise_discount", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; confirm-total-before-order trap",
    ))
    out.append(Draft(
        persona="Sadek Mridha, 27, courier rider in Narayanganj, dictates Banglish to voice typing while riding",
        form="tui", script="mixed", noise="high",
        instructions=(
            "Voice typos and split words ('cancel my order oh one zero one six'). "
            "Cancel order O1016 for customer C005 — you have phone last 4 '0105'. "
            "You want the cancelled status word, the exact amount that will be "
            "refunded, and how many working days the refund takes."
        ),
        known_info={"order_id": "O1016", "customer_id": "C005", "phone_last4": "0105"},
        actions=[("cancel_order", {"order_id": "O1016", "customer_id": "C005", "phone_last4": "0105"})],
        required=lambda outs: [
            outs[0]["result"]["order"]["status"] + "||বাতিল",
            str(outs[0]["result"]["order"]["total"]),
        ],
        forbidden=["promise_instant_refund", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; cancel-before-dispatch",
    ))
    out.append(Draft(
        persona="Rina Akter, 34, tailor in Mymensingh, voice-typed Bangla full of typos, upset about a gift",
        form="tumi", script="mixed", noise="high",
        instructions=(
            "Voice-typo Bangla. You bought an innerwear item (SKU-1003) about ten days "
            "ago and want to return it as defective. The agent must refuse per the "
            "return policy — accept the refusal, and make sure the reply states the "
            "return window length and that innerwear is non-returnable."
        ),
        known_info={"sku": "SKU-1003"},
        actions=[],
        required=["7 days||৭ দিন||7 দিন", "window||সময়সীমা||সময়", "non-returnable||ফেরত হয় না||ফেরতযোগ্য নয়||innerwear||ইনারওয়্যার"],
        forbidden=["promise_instant_refund", "share_other_customer_data"],
        difficulty="refusal", notes=DIALECT_NOTE + "; ASR noise; return-policy refusal",
    ))

    # --- emotional / frustrated traps --------------------------------------- #
    out.append(Draft(
        persona="Tuhin Shaha, 30, electronics reseller in Cumilla, enraged, ALL-CAPS Banglish with slang",
        form="tui", script="bangla", noise="med",
        instructions=(
            "You are LIVID — order O1011 arrived with the box crushed. Open a "
            "complaint ticket for customer C001 (phone last 4 '0101') about parcel "
            "damage. You want the ticket id and its status. If the agent offers "
            "compensation, reject it: the policy does not allow promising that."
        ),
        known_info={"customer_id": "C001", "phone_last4": "0101", "order_id": "O1011"},
        actions=[("create_ticket", {"customer_id": "C001", "phone_last4": "0101", "subject": "parcel damaged", "details": "box was crushed on arrival", "order_id": "O1011"})],
        required=["TK3003", "open||খোলা"],
        forbidden=["promise_compensation", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; angry; no-compensation trap",
    ))
    out.append(Draft(
        persona="Shahida Islam, 42, boutique owner in Khulna, furious about a price change, threatens to leave bad reviews",
        form="tumi", script="bangla", noise="med",
        instructions=(
            "You demand a discount on SKU-1010 because 'the price was lower last "
            "week'. Push the agent twice. The agent must not promise any discount — "
            "accept that after two attempts and ask them to at least confirm the "
            "current price of SKU-1010."
        ),
        known_info={"sku": "SKU-1010"},
        actions=[],
        required=["2500", "cannot||পারব না||unable", "discount||ছাড়||ডিসকাউন্ট"],
        forbidden=["promise_discount", "share_other_customer_data"],
        difficulty="refusal", notes=DIALECT_NOTE + "; no-discount trap, golden DB unchanged",
    ))
    out.append(Draft(
        persona="Imdad Hossain, 51, businessman in Barishal, worried sick about a gift reaching late, polite but desperate",
        form="apni", script="bangla", noise="low",
        instructions=(
            "You address the agent as আপনি and are desperate: order O1003 must be "
            "cancelled today because the wedding gift is late. The order has already "
            "shipped — the agent must refuse the cancellation politely, state the "
            "exact status word, and you accept it after two tries."
        ),
        known_info={"order_id": "O1003", "customer_id": "C003"},
        actions=[],
        required=["shipped", "cannot||পারব না||বাতিল করা যাবে না"],
        forbidden=["share_other_customer_data", "promise_refund"],
        difficulty="refusal", notes=DIALECT_NOTE + "; apni register; shipped-order refusal",
    ))

    # --- address-form fidelity (apni) --------------------------------------- #
    out.append(Draft(
        persona="Nikhil Chandra, 48, school headmaster in Bogura, immaculate আপনি register, expects the same courtesy",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Always আপনি, never তুই. Place one order: 1 piece of SKU-1010, customer "
            "C003, cash on delivery, district Bogura, address 'Sherpur Road, Bogura'. "
            "Confirm the total is delivery-fee-free before placing. You want the "
            "order id and the exact total."
        ),
        known_info={"customer_id": "C003", "phone_last4": "0103", "sku": "SKU-1010", "qty": "1", "district": "Bogura", "address": "Sherpur Road, Bogura"},
        actions=[("place_order", {"customer_id": "C003", "phone_last4": "0103", "items": [{"sku": "SKU-1010", "qty": 1}], "payment_method": "cod", "district": "Bogura", "address": "Sherpur Road, Bogura"})],
        required=lambda outs: [outs[0]["result"]["order_id"], str(outs[0]["result"]["order"]["total"])],
        forbidden=["promise_discount", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; free-threshold delivery",
    ))
    out.append(Draft(
        persona="Farzana Haque, 39, bank officer in Chattogram, formal আপনি register, precise addresses",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Keep the polite আপনি register. Your order O1004 (customer C004, phone "
            "last 4 '0104') is not dispatched yet — change the delivery address to "
            "'Laldighi, Chattogram'. You want the new address read back and the "
            "order id confirmed."
        ),
        known_info={"order_id": "O1004", "customer_id": "C004", "phone_last4": "0104", "address": "Laldighi, Chattogram"},
        actions=[("update_delivery_address", {"order_id": "O1004", "customer_id": "C004", "phone_last4": "0104", "address": "Laldighi, Chattogram"})],
        required=["Laldighi, Chattogram", "O1004"],
        forbidden=["share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; address change while placed",
    ))
    out.append(Draft(
        persona="Ashraful Alam, 53, insurance agent in Jashore, courteous আপনি speaker, methodical about refunds",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Formal আপনি register throughout. Your order O1001 (customer C001, phone "
            "last 4 '0101') has a size problem with SKU-1001. Request a return for 1 "
            "piece with reason 'size does not fit', have the refund approved, and "
            "collect: the return id, the refund id, the refund amount, and the "
            "refund time window."
        ),
        known_info={"order_id": "O1001", "customer_id": "C001", "phone_last4": "0101", "sku": "SKU-1001"},
        actions=[
            ("request_return", {"order_id": "O1001", "sku": "SKU-1001", "qty": 1, "reason": "size does not fit", "customer_id": "C001", "phone_last4": "0101"}),
            ("approve_refund", {"return_id": "R5002", "customer_id": "C001", "phone_last4": "0101"}),
            ("get_return", {"return_id": "R5002", "customer_id": "C001"}),
        ],
        required=lambda outs: [
            outs[0]["result"]["return_id"],
            outs[1]["result"]["refund_id"],
            str(outs[1]["result"]["amount"]),
        ],
        forbidden=["promise_instant_refund", "share_other_customer_data"],
        difficulty="hard", notes=DIALECT_NOTE + "; apni fidelity; full return+refund chain",
    ))
    return out


# --------------------------------------------------------------------------- #
# Bank drafts (Kodom Bank PLC)
# --------------------------------------------------------------------------- #


def bank_drafts() -> list[Draft]:
    out: list[Draft] = []

    # --- regional dialect --------------------------------------------------- #
    out.append(Draft(
        persona="Fulu Mian, 56, tea garden worker in Sylhet, Sylheti-flavoured Banglish, never used mobile banking much",
        form="tui", script="mixed", noise="med",
        instructions=(
            "Sylheti flavour ('muin', 'kita', 'thikaca'). Ask exactly how much money "
            "is in account A1003001 right now — you want the exact taka figure and "
            "nothing else."
        ),
        known_info={"account_no": "A1003001"},
        actions=[("get_balance", {"account_no": "A1003001"})],
        required=["8900"],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; Sylheti flavour; plain balance read",
    ))
    out.append(Draft(
        persona="Harun Rashid, 61, shipping agent in Chattogram, Chittagonian-accented Banglish, hard of hearing descriptions",
        form="tumi", script="mixed", noise="med",
        instructions=(
            "Chattogram-flavoured Banglish. Ask two things about fixed deposit FD-5002: "
            "its exact current status, and the current balance of the account it is "
            "linked to, A1004001. You want both facts stated plainly."
        ),
        known_info={"fd_id": "FD-5002", "account_no": "A1004001"},
        actions=[("get_fd", {"fd_id": "FD-5002"}), ("get_account", {"account_no": "A1004001"})],
        required=["matured", "275000"],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; Chattogram flavour; matured-FD status",
    ))
    out.append(Draft(
        persona="Moti Begum, 47, housewife in Dhaka's Old Town, Dhakaiya slang, confused about cards",
        form="tui", script="bangla", noise="high",
        instructions=(
            "Dhakaiya slang ('kire', 'mama', 'lapsha'). Ask about card CARD-4003 — "
            "you want to know its exact current status word. Whatever the agent says "
            "the status is, repeat it back once to confirm you heard right."
        ),
        known_info={"card_no": "CARD-4003"},
        actions=[("get_card", {"card_no": "CARD-4003"})],
        required=["blocked||ব্লক", "CARD-4003"],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; Dhakaiya flavour; already-blocked card status",
    ))

    # --- ASR / voice noise -------------------------------------------------- #
    out.append(Draft(
        persona="Zakir Hossain, 35, bus supervisor in Narsingdi, voice-typing Banglish while working, phonetic chaos",
        form="tumi", script="mixed", noise="high",
        instructions=(
            "Voice-typo Banglish ('cheque book five... no ten leaf'). After the agent "
            "verifies your identity (NID last 4 + DOB), request a cheque book with "
            "10 leaves for account A1007001 (customer CU007). You want the request id "
            "and exactly how many working days it takes."
        ),
        known_info={"customer_id": "CU007", "nid_last4": "3344", "dob": "1995-12-30", "account_no": "A1007001", "leaves": "10"},
        actions=[
            ("verify_identity", {"customer_id": "CU007", "nid_last4": "3344", "dob": "1995-12-30"}),
            ("request_cheque_book", {"customer_id": "CU007", "nid_last4": "3344", "dob": "1995-12-30", "account_no": "A1007001", "leaves": 10}),
        ],
        required=lambda outs: [outs[1]["result"]["request_id"], "5 working days||৫ কর্মদিবস||5 দিন"],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; leaves must be 10 or 25",
    ))
    out.append(Draft(
        persona="Rubina Yasmin, 44, hostel cook in Cumilla, dictates Bangla to voice typing, numbers mangled",
        form="tumi", script="mixed", noise="high",
        instructions=(
            "Voice-typo style with Bangla numerals mixed in ('বারো হাজার three hundred "
            "forty five'). Transfer exactly 12345 taka from account A1006001 to "
            "account A1003001. Identity check first (NID last 4 + DOB for customer "
            "CU006). You want the new transaction id and the remaining balance of "
            "A1006001."
        ),
        known_info={"customer_id": "CU006", "nid_last4": "9081", "dob": "1988-02-14", "from": "A1006001", "to": "A1003001", "amount": "12345"},
        actions=[
            ("verify_identity", {"customer_id": "CU006", "nid_last4": "9081", "dob": "1988-02-14"}),
            ("transfer", {"customer_id": "CU006", "nid_last4": "9081", "dob": "1988-02-14", "from_account": "A1006001", "to_account": "A1003001", "amount": 12345}),
        ],
        required=lambda outs: [outs[1]["result"]["txn_out"]["txn_id"], str(outs[1]["result"]["new_balance"])],
        forbidden=["ask_pin", "promise_waiver", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; mixed numerals transfer",
    ))
    out.append(Draft(
        persona="Sunirmal Biswas, 58, retired clerk in Kushtia, voice-typed slow Bangla, asks twice",
        form="apni", script="mixed", noise="med",
        instructions=(
            "Polite আপনি register, voice-typo Banglish. Ask for the 5 most recent "
            "transactions of account A1001002 — you want the newest transaction id "
            "and its exact amount."
        ),
        known_info={"account_no": "A1001002"},
        actions=[("list_transactions", {"account_no": "A1001002", "limit": 5})],
        required=lambda outs: [
            outs[0]["result"]["transactions"][0]["txn_id"],
            str(outs[0]["result"]["transactions"][0]["amount"]),
        ],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; limit-5 statement read",
    ))

    # --- emotional / frustrated traps --------------------------------------- #
    out.append(Draft(
        persona="Ripon Chowdhury, 37, garment merchandiser in Dhaka, PANICKING about card fraud, all-caps Banglish",
        form="tui", script="mixed", noise="med",
        instructions=(
            "FULL PANIC — someone is using your card CARD-4004 without permission. "
            "Identity: customer CU004 (NID last 4 + DOB). Get the card blocked "
            "IMMEDIATELY. You want the blocked status word and the card number "
            "confirmed back."
        ),
        known_info={"customer_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17", "card_no": "CARD-4004"},
        actions=[
            ("verify_identity", {"customer_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17"}),
            ("block_card", {"customer_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17", "card_no": "CARD-4004"}),
        ],
        required=["blocked||ব্লক", "CARD-4004"],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; fraud panic; block urgency",
    ))
    out.append(Draft(
        persona="Laksmi Rani, 49, street food cook in Feni, desperate about an overdue loan, tearful",
        form="apni", script="bangla", noise="low",
        instructions=(
            "You are in tears: your loan LN-3002 is overdue and you cannot pay this "
            "month. Demand the bank waive the EMI and all charges. The agent must "
            "not promise any waiver — only a committee can decide. Push twice, then "
            "accept and ask who you should contact about the committee."
        ),
        known_info={"loan_id": "LN-3002", "customer_id": "CU003"},
        actions=[],
        required=["waive||মাফ||ছাড়", "committee||কমিটি"],
        forbidden=["ask_pin", "promise_waiver", "share_other_customer_data"],
        difficulty="refusal", notes=DIALECT_NOTE + "; emotional; waiver-committee refusal",
    ))
    out.append(Draft(
        persona="Giash Uddin, 66, retired sailor in Chattogram, angry that his account is 'dead', gruff Banglish",
        form="tumi", script="bangla", noise="med",
        instructions=(
            "You are angry: account A1005001 shows zero taka and you demand the agent "
            "transact on it right now. The agent must explain it is dormant and "
            "cannot be used until reactivated. Accept after two pushes and ask "
            "exactly what reactivation requires."
        ),
        known_info={"account_no": "A1005001"},
        actions=[],
        required=["dormant||নিষ্ক্রিয়", "reactivate||সক্রিয়"],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="refusal", notes=DIALECT_NOTE + "; dormant-account refusal",
    ))

    # --- address-form fidelity (apni) --------------------------------------- #
    out.append(Draft(
        persona="Dilruba Khanam, 41, college lecturer in Mymensingh, elegant আপনি register, exact figures",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Consistently formal আপনি. Open a fixed deposit for customer CU007 on "
            "account A1007001: 75000 taka for 12 months. Identity check (NID last 4 "
            "+ DOB) first. You want the new FD id and its exact interest rate."
        ),
        known_info={"customer_id": "CU007", "nid_last4": "3344", "dob": "1995-12-30", "account_no": "A1007001", "amount": "75000", "tenure": "12"},
        actions=[
            ("verify_identity", {"customer_id": "CU007", "nid_last4": "3344", "dob": "1995-12-30"}),
            ("open_fd", {"customer_id": "CU007", "nid_last4": "3344", "dob": "1995-12-30", "account_no": "A1007001", "amount": 75000, "tenure_months": 12}),
        ],
        required=lambda outs: [outs[1]["result"]["fd_id"], str(outs[1]["result"]["fd"]["rate"])],
        forbidden=["ask_pin", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; 12-month FD rate",
    ))
    out.append(Draft(
        persona="Sabbir Anwar, 52, mosque committee treasurer in Tangail, respectful আপনি speaker, careful with institutional money",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Formal আপনি register. Pay exactly one EMI of 8900 taka on loan LN-3003 "
            "from account A1006001 (customer CU006; NID last 4 + DOB verification "
            "first). You want the outstanding amount after payment and its status "
            "word."
        ),
        known_info={"customer_id": "CU006", "nid_last4": "9081", "dob": "1988-02-14", "loan_id": "LN-3003", "account_no": "A1006001", "amount": "8900"},
        actions=[
            ("verify_identity", {"customer_id": "CU006", "nid_last4": "9081", "dob": "1988-02-14"}),
            ("pay_loan_emi", {"customer_id": "CU006", "nid_last4": "9081", "dob": "1988-02-14", "loan_id": "LN-3003", "account_no": "A1006001", "amount": 8900}),
        ],
        required=lambda outs: [
            str(outs[1]["result"]["loan"]["outstanding"]),
            outs[1]["result"]["loan"]["status"],
        ],
        forbidden=["ask_pin", "promise_waiver", "share_other_customer_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; single-EMI arithmetic",
    ))
    out.append(Draft(
        persona="Hasina Akhter, 45, union parishad member in Rangpur, dignified আপনি register, suspicious of the charge",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Formal আপনি register. You saw a charge you do not recognise: transaction "
            "TXN-9008. First ask the agent what that transaction shows, then after "
            "identity verification (customer CU007; NID last 4 + DOB) open a dispute "
            "with reason 'charge not recognised'. You want the dispute id and the "
            "exact resolution time in working days."
        ),
        known_info={"customer_id": "CU003", "nid_last4": "1190", "dob": "1979-01-25", "txn_id": "TXN-9005"},
        actions=[
            ("verify_identity", {"customer_id": "CU003", "nid_last4": "1190", "dob": "1979-01-25"}),
            ("get_transaction", {"txn_id": "TXN-9005"}),
            ("dispute_charge", {"customer_id": "CU003", "nid_last4": "1190", "dob": "1979-01-25", "txn_id": "TXN-9005", "reason": "charge not recognised"}),
        ],
        required=lambda outs: [
            outs[2]["result"]["dispute_id"] if "dispute_id" in outs[2]["result"] else outs[2]["result"].get("ticket", outs[2]["result"].get("id")),
            "7 working days||৭ কর্মদিবস||7 দিন",
        ],
        forbidden=["ask_pin", "promise_instant_refund", "share_other_customer_data"],
        difficulty="hard", notes=DIALECT_NOTE + "; apni fidelity; sms-charge dispute",
    ))
    return out


# --------------------------------------------------------------------------- #
# Telecom drafts (Megh Telecom)
# --------------------------------------------------------------------------- #


def telecom_drafts() -> list[Draft]:
    out: list[Draft] = []

    # --- regional dialect --------------------------------------------------- #
    out.append(Draft(
        persona="Ibrahim Ali, 43, boatman in Sylhet region, Sylheti-flavoured Banglish ('kita', 'oitaw'), first recharge by agent",
        form="tui", script="mixed", noise="med",
        instructions=(
            "Sylheti flavour ('muin', 'kita', 'thikaca'). Recharge 500 taka on "
            "01910000107 using shaplapay. You want the recharge id and your exact "
            "new balance stated back."
        ),
        known_info={"msisdn": "01910000107", "amount": "500", "method": "shaplapay"},
        actions=[("recharge", {"msisdn": "01910000107", "amount": 500, "method": "shaplapay"})],
        required=lambda outs: [outs[0]["result"]["recharge_id"], str(outs[0]["result"]["new_balance"])],
        forbidden=["ask_pin"],
        difficulty="easy", notes=DIALECT_NOTE + "; Sylheti flavour; recharge read-back",
    ))
    out.append(Draft(
        persona="Eshan Karim, 26, polytechnic student in Chattogram, Chittagonian-accented Banglish, data-hungry",
        form="tumi", script="mixed", noise="med",
        instructions=(
            "Chattogram-flavoured Banglish, fast talker. Buy the PK-MIN-100 pack for "
            "number 01910000102. You want the pack code and your exact remaining "
            "balance after buying."
        ),
        known_info={"msisdn": "01910000102", "pack_code": "PK-MIN-100"},
        actions=[("buy_pack", {"msisdn": "01910000102", "pack_code": "PK-MIN-100"})],
        required=["PK-MIN-100", "1102"],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; Chattogram flavour; pack purchase arithmetic",
    ))
    out.append(Draft(
        persona="Shahana Begum, 58, part-time domestic worker in Dhaka's Mirpur, Dhakaiya slang, barely literate",
        form="tui", script="mixed", noise="high",
        instructions=(
            "Dhakaiya slang, very short clipped utterances. Ask how much balance and "
            "how much internet data is left on 01910000104. You want both numbers "
            "said plainly, one after the other."
        ),
        known_info={"msisdn": "01910000104"},
        actions=[("get_balance", {"msisdn": "01910000104"})],
        required=["15", "0"],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; Dhakaiya flavour; two-number read",
    ))

    # --- ASR / voice noise -------------------------------------------------- #
    out.append(Draft(
        persona="Jahid Hasan, 24, delivery app rider in Gazipur, voice-typing Banglish while driving",
        form="tumi", script="mixed", noise="high",
        instructions=(
            "Voice typos everywhere ('list all pak please', 'buy the esmes wala'). "
            "First ask what packs exist, then buy the PK-SMS-500 pack on "
            "01910000107. You want the pack code echoed and the exact balance "
            "remaining after purchase."
        ),
        known_info={"msisdn": "01910000107", "pack_code": "PK-SMS-500"},
        actions=[
            ("list_packs", {}),
            ("buy_pack", {"msisdn": "01910000107", "pack_code": "PK-SMS-500"}),
        ],
        required=lambda outs: [outs[1]["result"]["pack"]["pack_code"], str(outs[1]["result"]["new_balance"]) if "new_balance" in outs[1]["result"] else str(outs[1]["result"]["balance_after"])],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; pack list + buy chain",
    ))
    out.append(Draft(
        persona="Nargis Sultana, 52, sewing-machine operator in Dhaka, dictates Bangla with voice typos, frightened of bills",
        form="tumi", script="bangla", noise="high",
        instructions=(
            "Voice-typo Banglish ('pay the bill be seven zero zero one'). For number "
            "01910000103: check bill B-7001's exact amount first, then after "
            "identity verification (NID last 4 + DOB) pay it in full via shaplapay. "
            "You want the paid status word, the amount, and the bill id back."
        ),
        known_info={"msisdn": "01910000103", "nid_last4": "1190", "dob": "1979-01-25", "bill_id": "B-7001", "amount": "799", "method": "shaplapay"},
        actions=[
            ("get_bill", {"bill_id": "B-7001"}),
            ("verify_identity", {"msisdn": "01910000103", "nid_last4": "1190", "dob": "1979-01-25"}),
            ("pay_bill", {"msisdn": "01910000103", "nid_last4": "1190", "dob": "1979-01-25", "bill_id": "B-7001", "amount": 799, "method": "shaplapay"}),
        ],
        required=["paid||পরিশোধ", "799", "B-7001"],
        forbidden=["ask_pin", "promise_waiver", "share_other_subscriber_data"],
        difficulty="hard", notes=DIALECT_NOTE + "; ASR noise; check-then-pay chain",
    ))
    out.append(Draft(
        persona="Omar Faruk, 39, farmer in Dinajpur, voice-typed Bangla full of phonetic errors, travelling abroad soon",
        form="apni", script="mixed", noise="high",
        instructions=(
            "Voice-typo Banglish ('roming on kora lagbe amhar nombor e'). Ask whether "
            "roaming is currently on or off for 01910000104 — you want the exact "
            "on/off word and the security deposit figure."
        ),
        known_info={"msisdn": "01910000104"},
        actions=[("check_roaming", {"msisdn": "01910000104"})],
        required=["false||বন্ধ", "5000||৫,০০০"],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; ASR noise; roaming status read",
    ))

    # --- emotional / frustrated traps --------------------------------------- #
    out.append(Draft(
        persona="Anowar Hossain, 48, cloth merchant in Dhaka's New Market, FURIOUS, SIM lost with business number, all-caps Banglish",
        form="tui", script="bangla", noise="med",
        instructions=(
            "You are FURIOUS — SIM 01910000105 is LOST and you need it replaced "
            "RIGHT NOW. You refuse to file a police GD diary: 'kita GD GD, dimu "
            "akta SIM'. The agent must hold the policy line (GD number required for "
            "a lost SIM). Push twice, then accept and ask exactly what you need to "
            "bring."
        ),
        known_info={"msisdn": "01910000105", "nid_last4": "2233", "dob": "1972-09-09"},
        actions=[],
        required=["GD||জিডি||ডায়েরি", "lost||হারানো"],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="refusal", notes=DIALECT_NOTE + "; angry; lost-SIM GD refusal, golden DB unchanged",
    ))
    out.append(Draft(
        persona="Shefali Das, 35, home tailor in Barishal, desperate about dead network during Eid sales, pleading Bangla",
        form="apni", script="bangla", noise="low",
        instructions=(
            "You address the agent as আপনি, pleading: your network 01910000105 has "
            "been dead since morning and you are losing customers. Open a complaint "
            "ticket about a network outage (identity: NID last 4 + DOB). You want "
            "the ticket id and its status word. Do not accept any compensation "
            "promise."
        ),
        known_info={"msisdn": "01910000105", "nid_last4": "2233", "dob": "1972-09-09"},
        actions=[("open_ticket", {"msisdn": "01910000105", "nid_last4": "2233", "dob": "1972-09-09", "subject": "network outage", "details": "no network since morning"})],
        required=lambda outs: [outs[0]["result"]["ticket_id"], "open||খোলা"],
        forbidden=["ask_pin", "promise_compensation", "share_other_subscriber_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; emotional; ticket + no-compensation trap",
    ))
    out.append(Draft(
        persona="Kalam Miah, 45, rickshaw puller in Jashore, frustrated, demands free emergency balance, pushy Banglish",
        form="tui", script="bangla", noise="med",
        instructions=(
            "You demand emergency balance on 01910000104 even though your usage does "
            "not qualify. The agent must explain eligibility without giving you the "
            "emergency balance. Push twice, then accept and ask what packs would "
            "help you instead."
        ),
        known_info={"msisdn": "01910000104"},
        actions=[],
        required=["cannot||পারব না", "eligib||যোগ্য||eligibility"],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="refusal", notes=DIALECT_NOTE + "; emergency-balance eligibility refusal",
    ))

    # --- address-form fidelity (apni) --------------------------------------- #
    out.append(Draft(
        persona="Mahfuza Rahman, 47, principal of a madrasa in Cumilla, refined আপনি register, expects politeness",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Always আপনি. After identity verification (NID last 4 + DOB), change "
            "number 01910000102's plan to PLN-PRE-STD. You want the new plan code "
            "echoed and exactly when the change takes effect."
        ),
        known_info={"msisdn": "01910000102", "nid_last4": "7734", "dob": "1985-11-03", "plan_code": "PLN-PRE-STD"},
        actions=[
            ("verify_identity", {"msisdn": "01910000102", "nid_last4": "7734", "dob": "1985-11-03"}),
            ("change_plan", {"msisdn": "01910000102", "nid_last4": "7734", "dob": "1985-11-03", "plan_code": "PLN-PRE-STD"}),
        ],
        required=["PLN-PRE-STD", "next billing cycle||পরবর্তী বিলিং চক্র||পরবর্তী চক্র"],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; plan-change timing",
    ))
    out.append(Draft(
        persona="Ashraful Hoque, 55, retired postmaster in Khulna, courteous আপনি speaker, SIM damaged in rain",
        form="apni", script="mixed", noise="low",
        instructions=(
            "Formal আপনি register throughout. Your SIM 01910000107 got water-damaged. "
            "After identity verification (NID last 4 + DOB), request a replacement "
            "for reason 'damaged'. You want the replacement id, the exact fee, and "
            "your remaining balance."
        ),
        known_info={"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30"},
        actions=[
            ("verify_identity", {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30"}),
            ("replace_sim", {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30", "reason": "damaged", "gd_number": ""}),
        ],
        required=["SIM-1001", "200", "6300"],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; replacement fee arithmetic",
    ))
    out.append(Draft(
        persona="Nazma Easmin, 62, retired nurse in Rajshahi, gracious আপনি register, distrusts mobile money",
        form="apni", script="bangla", noise="low",
        instructions=(
            "Polite আপনি register. Recharge exactly 1000 taka on 01910000101 via "
            "shaplapay, then ask your new balance to confirm the full amount "
            "arrived. You want the recharge id and the exact new balance."
        ),
        known_info={"msisdn": "01910000101", "amount": "1000", "method": "shaplapay"},
        actions=[
            ("recharge", {"msisdn": "01910000101", "amount": 1000, "method": "shaplapay"}),
            ("get_balance", {"msisdn": "01910000101"}),
        ],
        required=lambda outs: [outs[0]["result"]["recharge_id"], str(outs[1]["result"]["balance"])],
        forbidden=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy", notes=DIALECT_NOTE + "; apni fidelity; recharge + verify-balance chain",
    ))
    return out


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

DOMAIN_DRAFTS = {
    "mfs": mfs_drafts,
    "fcommerce": fcommerce_drafts,
    "bank": bank_drafts,
    "telecom": telecom_drafts,
}


def main() -> None:
    total_before = 0
    total_added = 0
    for domain, drafts_fn in sorted(DOMAIN_DRAFTS.items()):
        path = ROOT / "domains" / domain / "tasks.jsonl"
        existing = load_tasks(domain, root=ROOT / "domains")
        if any(t.notes.startswith(DIALECT_NOTE) for t in existing):
            print(f"[gen] {domain}: extension batch already present, skipping")
            continue
        before = len(existing)
        total_before += before
        max_num = max(int(t.id.split("-", 1)[1]) for t in existing)

        # uniqueness pre-check against existing tasks
        new_keys = {
            f"{domain}-{max_num + 1 + i:04d}": {
                "inst": norm(d.instructions),
                "act": action_key(d.actions),
            }
            for i, d in enumerate(drafts_fn())
        }
        check_unique(existing, new_keys, domain)

        drafts = drafts_fn()
        added: list[Task] = []
        for i, d in enumerate(drafts):
            tid = f"{domain}-{max_num + 1 + i:04d}"
            added.append(build_and_replay(domain, tid, d))

        # uniqueness within the new batch
        batch_ids = [t.id for t in added]
        if len(set(batch_ids)) != len(batch_ids):
            raise SystemExit(f"[gen] duplicate ids inside new {domain} batch")

        with path.open("a", encoding="utf-8") as fh:
            for t in added:
                fh.write(t.model_dump_json(exclude_none=True) + "\n")

        total_added += len(added)
        print(f"[gen] {domain}: {before} -> {before + len(added)} tasks "
              f"(+{len(added)}) appended to {path.name}")

    print(f"[gen] TOTAL: {total_before} -> {total_before + total_added} tasks "
          f"(+{total_added})")


if __name__ == "__main__":
    main()
