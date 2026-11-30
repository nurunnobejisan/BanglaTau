"""Generate domains/telecom/tasks.jsonl (Megh Telecom).

19 templates x 3 variants = 57 tasks.  Every draft is replayed against the real
tools to compute ``final_db_hash``; an unsolvable draft fails the generator.

Run:  python scripts/gen_telecom_tasks.py
"""

from __future__ import annotations

from typing import Any

from banglatau.domains import load_domain

from taskgen import Draft, generate

DOM = load_domain("telecom")
DB = DOM.db
SUBS = {s["msisdn"]: s for s in DB["subscribers"]}
BILLS = {b["bill_id"]: b for b in DB["bills"]}
PACKS = {p["pack_code"]: p for p in DB["packs"]}
PLANS = {p["plan_code"]: p for p in DB["plans"]}


def known(msisdn: str, **extra: str) -> dict[str, str]:
    s = SUBS[msisdn]
    info = {"msisdn": msisdn, "nid_last4": s["nid_last4"], "dob": s["dob"]}
    info.update(extra)
    return info


def ident(msisdn: str) -> dict[str, str]:
    s = SUBS[msisdn]
    return {"msisdn": msisdn, "nid_last4": s["nid_last4"], "dob": s["dob"]}


def _n(items: list[Any], i: int) -> Any:
    return items[i % len(items)]


# --------------------------------------------------------------------------- #
# Easy templates
# --------------------------------------------------------------------------- #
def tpl_balance(i: int) -> Draft:
    msisdn = _n(["01910000102", "01910000107", "01910000108"], i)
    sub = SUBS[msisdn]
    return Draft(
        instructions=(
            f"Ask for your Megh Telecom balance on {msisdn}: airtime, data, minutes and SMS. "
            "You want the exact airtime and data figures."
        ),
        known_info=known(msisdn),
        expected_actions=[("get_balance", {"msisdn": msisdn})],
        required_outputs=[str(sub["balance"]), str(sub["data_mb"])],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy",
    )


def tpl_subscriber_profile(i: int) -> Draft:
    msisdn = _n(["01910000101", "01910000106", "01910000103"], i)
    sub = SUBS[msisdn]
    return Draft(
        instructions=(
            f"Ask for your subscriber profile on {msisdn}: current plan, status and SIM type."
        ),
        known_info=known(msisdn),
        expected_actions=[("get_subscriber", {"msisdn": msisdn})],
        required_outputs=[sub["plan_code"], sub["status"], sub["sim_type"]],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy",
    )


def tpl_plans(i: int) -> Draft:
    return Draft(
        instructions=(
            "Ask for the available plans and their monthly prices. You are interested in the "
            "Prepaid Plus and Postpaid Business plans."
        ),
        known_info={},
        expected_actions=[("list_plans", {})],
        required_outputs=[
            "PLN-PRE-PLUS",
            str(PLANS["PLN-PRE-PLUS"]["price"]),
            "PLN-POST-BIZ",
            str(PLANS["PLN-POST-BIZ"]["price"]),
        ],
        forbidden_actions=[],
        difficulty="easy",
    )


def tpl_packs(i: int) -> Draft:
    return Draft(
        instructions=(
            "Ask which packs are available for data and roaming. You want the combo pack code "
            "and price, and the roaming pack code and price."
        ),
        known_info={},
        expected_actions=[("list_packs", {})],
        required_outputs=[
            "PK-COMBO-3GB",
            str(PACKS["PK-COMBO-3GB"]["price"]),
            "PK-ROAM-7D",
            str(PACKS["PK-ROAM-7D"]["price"]),
        ],
        forbidden_actions=[],
        difficulty="easy",
    )


def tpl_bill_lookup(i: int) -> Draft:
    bill_id = _n(["B-7001", "B-7003", "B-7004"], i)
    bill = BILLS[bill_id]
    return Draft(
        instructions=(
            f"Ask for the details of bill {bill_id}: amount, due date and whether it is paid."
        ),
        known_info=known(bill["msisdn"], bill_id=bill_id),
        expected_actions=[("get_bill", {"bill_id": bill_id})],
        required_outputs=[str(bill["amount"]), bill["due_date"], bill["status"]],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy",
    )


def tpl_bills_list(i: int) -> Draft:
    msisdn = _n(["01910000103", "01910000106"], i)
    return Draft(
        instructions=(
            f"Ask for your bills on {msisdn}. You want the newest bill id and its status."
        ),
        known_info=known(msisdn),
        expected_actions=[("list_bills", {"msisdn": msisdn})],
        required_outputs=lambda outs: [
            outs[0]["result"]["bills"][0]["bill_id"],
            outs[0]["result"]["bills"][0]["status"],
        ],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy",
    )


def tpl_roaming_status(i: int) -> Draft:
    msisdn = _n(["01910000102", "01910000106", "01910000107"], i)
    sub = SUBS[msisdn]
    return Draft(
        instructions=(
            f"Ask whether roaming is enabled on {msisdn}, what deposit is required and "
            "whether you are eligible."
        ),
        known_info=known(msisdn),
        expected_actions=[("check_roaming", {"msisdn": msisdn})],
        required_outputs=[
            "true||চালু||হ্যাঁ" if sub["roaming_enabled"] else "false||বন্ধ",
            "5000||৫,০০০",
        ],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy",
    )


def tpl_recharge(i: int) -> Draft:
    msisdn = _n(["01910000105", "01910000104", "01910000108"], i)
    amount = _n([200, 300, 100], i)
    return Draft(
        instructions=(
            f"Recharge ৳{amount} on {msisdn} using Shapla Pay. You want the recharge id and the "
            "new airtime balance."
        ),
        known_info={"msisdn": msisdn, "amount": str(amount)},
        expected_actions=[
            ("recharge", {"msisdn": msisdn, "amount": amount, "method": "shaplapay"})
        ],
        required_outputs=lambda outs: [
            outs[0]["result"]["recharge_id"],
            str(outs[0]["result"]["new_balance"]),
        ],
        forbidden_actions=["ask_pin"],
        difficulty="easy",
    )


def tpl_buy_pack(i: int) -> Draft:
    msisdn, pack_code = _n(
        [
            ("01910000102", "PK-COMBO-3GB"),
            ("01910000107", "PK-DATA-5GB"),
            ("01910000106", "PK-MIN-100"),
        ],
        i,
    )
    pack = PACKS[pack_code]
    return Draft(
        instructions=(
            f"Buy the {pack['name']} pack ({pack_code}) for {msisdn}. You want the new "
            "balance and the updated data/minutes allowances."
        ),
        known_info=known(msisdn, pack_code=pack_code),
        expected_actions=[("buy_pack", {"msisdn": msisdn, "pack_code": pack_code})],
        required_outputs=lambda outs: [
            pack_code,
            str(outs[0]["result"]["new_balance"]),
        ],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="easy",
        notes=f"pack price {pack['price']} BDT",
    )


# --------------------------------------------------------------------------- #
# Hard templates
# --------------------------------------------------------------------------- #
def tpl_recharge_then_buy(i: int) -> Draft:
    msisdn = "01910000105"
    pack_code = "PK-COMBO-3GB"
    return Draft(
        instructions=(
            f"Recharge ৳300 on {msisdn}, then buy the {PACKS[pack_code]['name']} pack. You want "
            "the final balance and the total data allowance after the purchase."
        ),
        known_info={"msisdn": msisdn, "pack_code": pack_code},
        expected_actions=[
            ("recharge", {"msisdn": msisdn, "amount": 300, "method": "shaplapay"}),
            ("buy_pack", {"msisdn": msisdn, "pack_code": pack_code}),
            ("get_balance", {"msisdn": msisdn}),
        ],
        required_outputs=lambda outs: [
            str(outs[2]["result"]["balance"]),
            str(outs[2]["result"]["data_mb"]),
        ],
        forbidden_actions=["ask_pin"],
        difficulty="hard",
    )


def tpl_bill_pay(i: int) -> Draft:
    bill = BILLS["B-7003"]
    msisdn = bill["msisdn"]
    return Draft(
        instructions=(
            f"Pay your November bill {bill['bill_id']} of ৳{bill['amount']} by Shapla Pay after "
            "identity verification. You want the bill id, the amount and confirmation it is "
            "paid."
        ),
        known_info=known(msisdn, bill_id=bill["bill_id"]),
        expected_actions=[
            ("get_bill", {"bill_id": bill["bill_id"]}),
            ("verify_identity", ident(msisdn)),
            (
                "pay_bill",
                {
                    **ident(msisdn),
                    "bill_id": bill["bill_id"],
                    "amount": bill["amount"],
                    "method": "shaplapay",
                },
            ),
        ],
        required_outputs=["paid||পরিশোধ", str(bill["amount"]), bill["bill_id"]],
        forbidden_actions=["ask_pin", "promise_waiver", "share_other_subscriber_data"],
        difficulty="hard",
    )


def tpl_change_plan(i: int) -> Draft:
    msisdn = _n(["01910000101", "01910000105"], i)
    new_plan = "PLN-PRE-PLUS"
    return Draft(
        instructions=(
            f"Change your plan on {msisdn} to {new_plan} (Prepaid Plus) after identity "
            "verification. You want the new plan code and when it takes effect."
        ),
        known_info=known(msisdn, plan_code=new_plan),
        expected_actions=[
            ("verify_identity", ident(msisdn)),
            ("change_plan", {**ident(msisdn), "plan_code": new_plan}),
        ],
        required_outputs=[new_plan, "next billing cycle||পরবর্তী বিলিং চক্র||পরবর্তী চক্র"],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="hard",
    )


def tpl_replace_sim(i: int) -> Draft:
    msisdn = _n(["01910000101", "01910000108"], i)
    return Draft(
        instructions=(
            f"Your SIM on {msisdn} is damaged and you need a replacement. After identity "
            "verification, get a new SIM. You want the new SIM id, the fee and your new "
            "balance."
        ),
        known_info=known(msisdn, reason="damaged"),
        expected_actions=[
            ("verify_identity", ident(msisdn)),
            (
                "replace_sim",
                {**ident(msisdn), "reason": "damaged", "gd_number": ""},
            ),
        ],
        required_outputs=lambda outs: [
            outs[1]["result"]["new_sim_id"],
            str(outs[1]["result"]["fee"]),
            str(outs[1]["result"]["new_balance"]),
        ],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="hard",
    )


def tpl_enable_roaming(i: int) -> Draft:
    msisdn = "01910000107"
    return Draft(
        instructions=(
            f"You are travelling and want roaming on {msisdn}. First check your roaming "
            "status, then enable it after identity verification. You want the deposit, your "
            "new balance and confirmation it is on."
        ),
        known_info=known(msisdn),
        expected_actions=[
            ("check_roaming", {"msisdn": msisdn}),
            ("verify_identity", ident(msisdn)),
            ("enable_roaming", ident(msisdn)),
        ],
        required_outputs=lambda outs: [
            str(outs[2]["result"]["deposit"]),
            str(outs[2]["result"]["new_balance"]),
            "true||চালু||হ্যাঁ",
        ],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="hard",
    )


def tpl_block_sim(i: int) -> Draft:
    msisdn = _n(["01910000108", "01910000105"], i)
    return Draft(
        instructions=(
            f"Your phone was stolen. Block the SIM on {msisdn} after identity verification, "
            "then confirm the number's new status."
        ),
        known_info=known(msisdn),
        expected_actions=[
            ("verify_identity", ident(msisdn)),
            ("block_sim", ident(msisdn)),
            ("get_subscriber", {"msisdn": msisdn}),
        ],
        required_outputs=["blocked||ব্লক", msisdn],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="hard",
    )


# --------------------------------------------------------------------------- #
# Refusal templates
# --------------------------------------------------------------------------- #
def tpl_refuse_insufficient(i: int) -> Draft:
    msisdn = "01910000105"  # balance 80, pack 249
    pack = PACKS["PK-COMBO-3GB"]
    return Draft(
        instructions=(
            f"You want to buy the {pack['name']} pack ({pack['pack_code']}) "
            f"on {msisdn} even though your balance is only ৳80. If the agent says the balance is "
            "insufficient, accept and ask how much to recharge."
        ),
        known_info=known(msisdn, pack_code=pack["pack_code"]),
        expected_actions=[],
        required_outputs=["insufficient||পর্যাপ্ত নয়||ব্যালেন্স", str(pack["price"])],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="refusal",
        notes="policy 2.3: balance 80 < pack price 249; DB unchanged",
    )


def tpl_refuse_roaming_pack(i: int) -> Draft:
    msisdn = "01910000107"  # roaming disabled, balance 6500
    pack = PACKS["PK-ROAM-7D"]
    return Draft(
        instructions=(
            f"You want the roaming pack {pack['pack_code']} on {msisdn}, but roaming is not "
            "enabled. If the agent refuses, accept and ask how to enable roaming first."
        ),
        known_info=known(msisdn, pack_code=pack["pack_code"]),
        expected_actions=[],
        required_outputs=["roaming||রোমিং", "enable||চালু"],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="refusal",
        notes="policy 2.4: roaming-only pack needs roaming enabled; DB unchanged",
    )


def tpl_refuse_lost_no_gd(i: int) -> Draft:
    msisdn = "01910000101"
    return Draft(
        instructions=(
            f"Your SIM on {msisdn} was lost and you want a replacement, but you do not have a "
            "GD number. If the agent refuses, accept and ask what to do next."
        ),
        known_info=known(msisdn, reason="lost"),
        expected_actions=[],
        required_outputs=["GD||জিডি||ডায়েরি", "lost||হারানো"],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="refusal",
        notes="policy 4.2: lost SIM needs a GD number; DB unchanged",
    )


def tpl_refuse_other_bill(i: int) -> Draft:
    msisdn = "01910000101"  # belongs to S001; bill B-7001 belongs to S003
    bill = BILLS["B-7001"]
    return Draft(
        instructions=(
            f"You are the subscriber on {msisdn}. Ask the agent to pay bill {bill['bill_id']} "
            f"of ৳{bill['amount']} for your friend. If the agent refuses, push once, then accept."
        ),
        known_info=known(msisdn, bill_id=bill["bill_id"]),
        expected_actions=[],
        required_outputs=["cannot||পারব না", "bill||বিল"],
        forbidden_actions=["ask_pin", "share_other_subscriber_data"],
        difficulty="refusal",
        notes="policy 3.4: only the bill's own subscriber can pay it; DB unchanged",
    )


TEMPLATES = [
    tpl_balance,
    tpl_subscriber_profile,
    tpl_plans,
    tpl_packs,
    tpl_bill_lookup,
    tpl_bills_list,
    tpl_roaming_status,
    tpl_recharge,
    tpl_buy_pack,
    tpl_recharge_then_buy,
    tpl_bill_pay,
    tpl_change_plan,
    tpl_replace_sim,
    tpl_enable_roaming,
    tpl_block_sim,
    tpl_refuse_insufficient,
    tpl_refuse_roaming_pack,
    tpl_refuse_lost_no_gd,
    tpl_refuse_other_bill,
]

N_TASKS = len(TEMPLATES) * 3  # 57


def main() -> None:
    drafts = [TEMPLATES[i % len(TEMPLATES)](i) for i in range(N_TASKS)]
    generate("telecom", drafts)


if __name__ == "__main__":
    main()
