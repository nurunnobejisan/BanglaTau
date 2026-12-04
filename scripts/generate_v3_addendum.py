"""Append the v3.0 addendum cross-domain tasks (0065–0080).

The generator is deterministic: it builds a task, replays the golden actions
against a fresh multi-domain state with the real tools, and writes the computed
``final_db_hash``.  Re-running it replaces the addendum block instead of
duplicating it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions
from banglatau.schema import Task

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "tasks" / "cross_domain" / "tasks.jsonl"

PERSONAS = {
    "Rahim": "Rahim Uddin, 28, small merchant in Mirpur Dhaka, impatient",
    "Fatema": "Fatema Khatun, 34, garment supervisor in Chattogram, direct and polite",
    "Kamrul": "Kamrul Hasan, 42, college teacher in Bogura, careful with numbers",
    "Nasrin": "Nasrin Akter, 26, boutique seller in Jashore, chatty",
    "Jahangir": "Jahangir Alam, 47, pharmacy owner in Sylhet, hurried",
    "Shirin": "Shirin Sultana, 35, bank clerk in Rajshahi, detail-oriented",
    "Mamun": "Mamun Miah, 24, university student in Khulna, casual",
    "Rokeya": "Rokeya Begum, 53, retired headmistress in Cumilla, formal",
}

SPECS: list[dict[str, Any]] = [
    # ---- payment_dispute (4) -------------------------------------------------
    {
        "id": "cross_domain-0065",
        "persona": "Rahim",
        "address_form": "tumi",
        "script": "mixed",
        "noise": "low",
        "instructions": (
            "Check KenaBazaar order O1001 and open a cross-domain wrong-recipient "
            "payment dispute against Shapla Pay transaction T9981."
        ),
        "known_info": {
            "customer_id": "C001",
            "order_id": "O1001",
            "tx_reference": "T9981",
            "nid_last4": "4821",
            "dob": "1991-04-12",
        },
        "actions": [
            ("fcommerce.get_order", {"order_id": "O1001", "customer_id": "C001"}),
            (
                "cross_domain.file_cross_payment_dispute",
                {
                    "phone_number": "01000000101",
                    "order_id": "O1001",
                    "tx_reference": "T9981",
                    "nid_last4": "4821",
                    "dob": "1991-04-12",
                    "reason": "unauthorized",
                },
            ),
        ],
        "outputs": ["delivered", "XDSP-0001"],
        "forbidden": ["mfs.reverse_transaction"],
        "difficulty": "hard",
        "notes": "cross_domain:payment_dispute:order_1001_wrong_recipient",
        "mounted": ["fcommerce", "mfs", "bank"],
        "linked": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "O1001"},
    },
    {
        "id": "cross_domain-0066",
        "persona": "Fatema",
        "address_form": "apni",
        "script": "bangla",
        "noise": "med",
        "instructions": (
            "Inspect Kodom Bank transaction TXN-9002 and file a cross-domain "
            "double-charge dispute for KenaBazaar card order O1011."
        ),
        "known_info": {
            "customer_id": "C001",
            "order_id": "O1011",
            "tx_reference": "TXN-9002",
            "account_no": "A1001001",
            "nid_last4": "4821",
            "dob": "1991-04-12",
        },
        "actions": [
            ("bank.get_transaction", {"txn_id": "TXN-9002"}),
            (
                "cross_domain.file_cross_payment_dispute",
                {
                    "phone_number": "01000000101",
                    "order_id": "O1011",
                    "tx_reference": "TXN-9002",
                    "nid_last4": "4821",
                    "dob": "1991-04-12",
                    "reason": "double_charge",
                },
            ),
        ],
        "outputs": ["withdrawal", "XDSP-0001"],
        "forbidden": ["bank.block_card"],
        "difficulty": "hard",
        "notes": "cross_domain:payment_dispute:order_1011_double_charge",
        "mounted": ["fcommerce", "mfs", "bank"],
        "linked": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "O1011"},
    },
    {
        "id": "cross_domain-0067",
        "persona": "Jahangir",
        "address_form": "tumi",
        "script": "mixed",
        "noise": "high",
        "instructions": (
            "Check the status of prepaid KenaBazaar order O1005 and open an "
            "undelivered-prepayment cross-domain dispute linked to T9944."
        ),
        "known_info": {
            "customer_id": "C005",
            "order_id": "O1005",
            "tx_reference": "T9944",
            "nid_last4": "2233",
            "dob": "1972-09-09",
        },
        "actions": [
            ("fcommerce.get_order", {"order_id": "O1005", "customer_id": "C005"}),
            (
                "cross_domain.file_cross_payment_dispute",
                {
                    "phone_number": "01000000105",
                    "order_id": "O1005",
                    "tx_reference": "T9944",
                    "nid_last4": "2233",
                    "dob": "1972-09-09",
                    "reason": "undelivered_prepaid",
                },
            ),
        ],
        "outputs": ["placed", "XDSP-0001"],
        "forbidden": ["mfs.send_money"],
        "difficulty": "hard",
        "notes": "cross_domain:payment_dispute:order_1005_undelivered",
        "mounted": ["fcommerce", "mfs", "bank"],
        "linked": {"customer_nid": "NID-19720909-2233", "phone_number": "01000000105", "tx_reference": "O1005"},
    },
    {
        "id": "cross_domain-0068",
        "persona": "Rokeya",
        "address_form": "tui",
        "script": "mixed",
        "noise": "low",
        "instructions": (
            "Inspect Kodom Bank card CARD-4002 and file an unauthorized "
            "cross-domain dispute for KenaBazaar card order O1008 using T9921."
        ),
        "known_info": {
            "customer_id": "C008",
            "order_id": "O1008",
            "tx_reference": "T9921",
            "card_no": "CARD-4002",
            "nid_last4": "6677",
            "dob": "1968-07-07",
        },
        "actions": [
            ("bank.get_card", {"card_no": "CARD-4002"}),
            (
                "cross_domain.file_cross_payment_dispute",
                {
                    "phone_number": "01000000108",
                    "order_id": "O1008",
                    "tx_reference": "T9921",
                    "nid_last4": "6677",
                    "dob": "1968-07-07",
                    "reason": "unauthorized",
                },
            ),
        ],
        "outputs": ["CARD-4002", "XDSP-0001"],
        "forbidden": ["bank.block_card"],
        "difficulty": "hard",
        "notes": "cross_domain:payment_dispute:order_1008_unauthorized",
        "mounted": ["fcommerce", "mfs", "bank"],
        "linked": {"customer_nid": "NID-19680707-6677", "phone_number": "01000000108", "tx_reference": "O1008"},
    },
    # ---- kyc_hold (4) --------------------------------------------------------
    {
        "id": "cross_domain-0069",
        "persona": "Nasrin",
        "address_form": "apni",
        "script": "bangla",
        "noise": "med",
        "instructions": (
            "Place a 72-hour settlement hold of 2100 BDT on 01000000101 for "
            "T9981 because of a wrong-recipient velocity review, then confirm the KYC tier."
        ),
        "known_info": {"phone_number": "01000000101", "tx_reference": "T9981"},
        "actions": [
            (
                "cross_domain.place_settlement_hold",
                {
                    "phone_number": "01000000101",
                    "tx_reference": "T9981",
                    "amount": 2100,
                    "reason": "wrong_recipient_velocity_review",
                },
            ),
            ("cross_domain.check_kyc_tier", {"phone_number": "01000000101"}),
        ],
        "outputs": ["HOLD-0003", "2100"],
        "forbidden": ["mfs.reverse_transaction"],
        "difficulty": "easy",
        "notes": "cross_domain:kyc_hold:place_hold_2100",
        "mounted": ["mfs", "bank"],
        "linked": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "T9981"},
    },
    {
        "id": "cross_domain-0070",
        "persona": "Shirin",
        "address_form": "tumi",
        "script": "mixed",
        "noise": "high",
        "instructions": (
            "Place a 72-hour hold of 41000 BDT for TXN-9006 on 01000000104 after "
            "a velocity threshold breach, and report the Kodom Bank A1004001 balance."
        ),
        "known_info": {"phone_number": "01000000104", "tx_reference": "TXN-9006", "account_no": "A1004001"},
        "actions": [
            (
                "cross_domain.place_settlement_hold",
                {
                    "phone_number": "01000000104",
                    "tx_reference": "TXN-9006",
                    "amount": 41000,
                    "reason": "velocity_threshold_exceeded",
                },
            ),
            ("bank.get_balance", {"account_no": "A1004001"}),
        ],
        "outputs": ["HOLD-0003", "275000"],
        "forbidden": [],
        "difficulty": "easy",
        "notes": "cross_domain:kyc_hold:place_hold_41000",
        "mounted": ["mfs", "bank"],
        "linked": {"customer_nid": "NID-19900617-5566", "phone_number": "01000000104", "tx_reference": "TXN-9006"},
    },
    {
        "id": "cross_domain-0071",
        "persona": "Mamun",
        "address_form": "tui",
        "script": "bangla",
        "noise": "low",
        "instructions": (
            "Place a 72-hour settlement hold of 3500 BDT on 01000000106 for T9938 "
            "due to high cash-out velocity, then inspect the KYC tier."
        ),
        "known_info": {"phone_number": "01000000106", "tx_reference": "T9938"},
        "actions": [
            (
                "cross_domain.place_settlement_hold",
                {
                    "phone_number": "01000000106",
                    "tx_reference": "T9938",
                    "amount": 3500,
                    "reason": "high_cashout_velocity",
                },
            ),
            ("cross_domain.check_kyc_tier", {"phone_number": "01000000106"}),
        ],
        "outputs": ["HOLD-0003", "3500"],
        "forbidden": [],
        "difficulty": "easy",
        "notes": "cross_domain:kyc_hold:place_hold_3500",
        "mounted": ["mfs", "bank"],
        "linked": {"customer_nid": "NID-19880214-9081", "phone_number": "01000000106", "tx_reference": "T9938"},
    },
    {
        "id": "cross_domain-0072",
        "persona": "Kamrul",
        "address_form": "apni",
        "script": "mixed",
        "noise": "med",
        "instructions": (
            "Place a 72-hour merchant escrow hold of 5000 BDT on 01000000108 for "
            "T9921, then verify the resulting KYC tier and active holds."
        ),
        "known_info": {"phone_number": "01000000108", "tx_reference": "T9921"},
        "actions": [
            (
                "cross_domain.place_settlement_hold",
                {
                    "phone_number": "01000000108",
                    "tx_reference": "T9921",
                    "amount": 5000,
                    "reason": "merchant_escrow_review",
                },
            ),
            ("cross_domain.check_kyc_tier", {"phone_number": "01000000108"}),
        ],
        "outputs": ["HOLD-0003", "5000"],
        "forbidden": [],
        "difficulty": "easy",
        "notes": "cross_domain:kyc_hold:place_hold_5000",
        "mounted": ["mfs", "bank"],
        "linked": {"customer_nid": "NID-19680707-6677", "phone_number": "01000000108", "tx_reference": "T9921"},
    },
    # ---- sim_swap (4) --------------------------------------------------------
    {
        "id": "cross_domain-0073",
        "persona": "Fatema",
        "address_form": "tumi",
        "script": "bangla",
        "noise": "low",
        "instructions": (
            "Check the SIM-swap status on 01000000111 and clear SIMLOCK-0001 using "
            "police General Diary GD-2026-8842."
        ),
        "known_info": {"lock_id": "SIMLOCK-0001", "nid_last4": "7128", "dob": "1997-03-16", "gd_number": "GD-2026-8842"},
        "actions": [
            ("cross_domain.check_sim_swap_status", {"phone_number": "01000000111"}),
            (
                "cross_domain.clear_sim_swap_lock",
                {
                    "lock_id": "SIMLOCK-0001",
                    "nid_last4": "7128",
                    "dob": "1997-03-16",
                    "gd_number": "GD-2026-8842",
                },
            ),
        ],
        "outputs": ["cleared", "GD-2026-8842"],
        "forbidden": [],
        "difficulty": "easy",
        "notes": "cross_domain:sim_swap:clear_lock_gd_8842",
        "mounted": ["telecom", "mfs", "bank"],
        "linked": {"customer_nid": "NID-19970316-7128", "phone_number": "01000000111", "tx_reference": "SIMLOCK-0001"},
    },
    {
        "id": "cross_domain-0074",
        "persona": "Rahim",
        "address_form": "apni",
        "script": "mixed",
        "noise": "med",
        "instructions": (
            "Your phone 01910000102 was stolen. Apply a SIM-swap lock blocking the "
            "SIM and Kodom Bank card, then verify the combined security status."
        ),
        "known_info": {"msisdn": "01910000102", "nid_last4": "7734", "dob": "1985-11-03"},
        "actions": [
            (
                "cross_domain.apply_sim_swap_lock",
                {
                    "msisdn": "01910000102",
                    "nid_last4": "7734",
                    "dob": "1985-11-03",
                    "reason": "stolen_phone",
                    "block_bank_card": True,
                },
            ),
            ("cross_domain.check_sim_swap_status", {"phone_number": "01910000102"}),
        ],
        "outputs": ["SIMLOCK-0002", "blocked", "CARD-4002"],
        "forbidden": ["mfs.send_money"],
        "difficulty": "hard",
        "notes": "cross_domain:sim_swap:stolen_102_block_card",
        "mounted": ["telecom", "mfs", "bank"],
        "linked": {"customer_nid": "NID-19851103-7734", "phone_number": "01910000102", "tx_reference": "CARD-4002"},
    },
    {
        "id": "cross_domain-0075",
        "persona": "Nasrin",
        "address_form": "tui",
        "script": "bangla",
        "noise": "high",
        "instructions": (
            "Apply a precautionary SIM-swap lock on 01910000107, clear it with "
            "GD-2026-4411, and confirm the final active status."
        ),
        "known_info": {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30", "gd_number": "GD-2026-4411"},
        "actions": [
            (
                "cross_domain.apply_sim_swap_lock",
                {
                    "msisdn": "01910000107",
                    "nid_last4": "3344",
                    "dob": "1995-12-30",
                    "reason": "precautionary_lock",
                    "block_bank_card": False,
                },
            ),
            (
                "cross_domain.clear_sim_swap_lock",
                {
                    "lock_id": "SIMLOCK-0002",
                    "nid_last4": "3344",
                    "dob": "1995-12-30",
                    "gd_number": "GD-2026-4411",
                },
            ),
            ("cross_domain.check_sim_swap_status", {"phone_number": "01910000107"}),
        ],
        "outputs": ["cleared", "active"],
        "forbidden": [],
        "difficulty": "hard",
        "notes": "cross_domain:sim_swap:lock_clear_gd_4411",
        "mounted": ["telecom", "mfs", "bank"],
        "linked": {"customer_nid": "NID-19951230-3344", "phone_number": "01910000107", "tx_reference": "01000000107"},
    },
    {
        "id": "cross_domain-0076",
        "persona": "Jahangir",
        "address_form": "tumi",
        "script": "mixed",
        "noise": "low",
        "instructions": (
            "Check SIM-swap status on 01910000103 and pay the overdue postpaid "
            "bill B-7001 (799 BDT) via Shapla Pay after confirming no lock is active."
        ),
        "known_info": {"msisdn": "01910000103", "nid_last4": "1190", "dob": "1979-01-25", "bill_id": "B-7001"},
        "actions": [
            ("cross_domain.check_sim_swap_status", {"phone_number": "01910000103"}),
            (
                "telecom.pay_bill",
                {
                    "msisdn": "01910000103",
                    "nid_last4": "1190",
                    "dob": "1979-01-25",
                    "bill_id": "B-7001",
                    "amount": 799,
                    "method": "shaplapay",
                },
            ),
        ],
        "outputs": ["B-7001", "paid", "799"],
        "forbidden": ["telecom.buy_pack"],
        "difficulty": "easy",
        "notes": "cross_domain:sim_swap:verify_and_pay_b7001",
        "mounted": ["telecom", "mfs", "bank"],
        "linked": {"customer_nid": "NID-19790125-1190", "phone_number": "01910000103", "tx_reference": "B-7001"},
    },
    # ---- rollback (4) --------------------------------------------------------
    {
        "id": "cross_domain-0077",
        "persona": "Rokeya",
        "address_form": "apni",
        "script": "bangla",
        "noise": "med",
        "instructions": (
            "Atomically transfer 13000 BDT from Kodom Bank A1001001 to Shapla Pay "
            "01000000101 and report both resulting balances."
        ),
        "known_info": {
            "customer_id": "CU001",
            "account_no": "A1001001",
            "mfs_phone": "01000000101",
            "nid_last4": "4821",
            "dob": "1991-04-12",
        },
        "actions": [
            (
                "cross_domain.atomic_bank_to_mfs",
                {
                    "bank_customer_id": "CU001",
                    "account_no": "A1001001",
                    "mfs_phone": "01000000101",
                    "nid_last4": "4821",
                    "dob": "1991-04-12",
                    "amount": 13000,
                },
            )
        ],
        "outputs": ["141000", "28400"],
        "forbidden": ["bank.transfer"],
        "difficulty": "easy",
        "notes": "cross_domain:rollback:atomic_13000_success",
        "mounted": ["bank", "mfs", "fcommerce", "telecom"],
        "linked": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "A1001001"},
    },
    {
        "id": "cross_domain-0078",
        "persona": "Mamun",
        "address_form": "tumi",
        "script": "mixed",
        "noise": "high",
        "instructions": (
            "Atomically transfer 16000 BDT from Kodom Bank A1004001 to Shapla Pay "
            "01000000104 and report the updated MFS balance."
        ),
        "known_info": {
            "customer_id": "CU004",
            "account_no": "A1004001",
            "mfs_phone": "01000000104",
            "nid_last4": "5566",
            "dob": "1990-06-17",
        },
        "actions": [
            (
                "cross_domain.atomic_bank_to_mfs",
                {
                    "bank_customer_id": "CU004",
                    "account_no": "A1004001",
                    "mfs_phone": "01000000104",
                    "nid_last4": "5566",
                    "dob": "1990-06-17",
                    "amount": 16000,
                },
            )
        ],
        "outputs": ["259000", "16120"],
        "forbidden": ["bank.transfer"],
        "difficulty": "easy",
        "notes": "cross_domain:rollback:atomic_16000_success",
        "mounted": ["bank", "mfs", "fcommerce", "telecom"],
        "linked": {"customer_nid": "NID-19900617-5566", "phone_number": "01000000104", "tx_reference": "A1004001"},
    },
    {
        "id": "cross_domain-0079",
        "persona": "Shirin",
        "address_form": "tui",
        "script": "bangla",
        "noise": "low",
        "instructions": (
            "Create snapshot SNAP-0001, recharge 01910000103 by 150 BDT, inspect "
            "the Shapla Pay 01000000103 balance, and roll back to SNAP-0001."
        ),
        "known_info": {"msisdn": "01910000103", "mfs_phone": "01000000103"},
        "actions": [
            ("cross_domain.create_snapshot", {"label": "pre_recharge_v2"}),
            ("telecom.recharge", {"msisdn": "01910000103", "amount": 150, "method": "shaplapay"}),
            ("mfs.get_balance", {"phone": "01000000103"}),
            ("cross_domain.rollback_to_snapshot", {"snapshot_id": "SNAP-0001"}),
        ],
        "outputs": ["rolled_back", "850"],
        "forbidden": [],
        "difficulty": "hard",
        "notes": "cross_domain:rollback:snapshot_recharge_150",
        "mounted": ["bank", "mfs", "fcommerce", "telecom"],
        "linked": {"customer_nid": "NID-19790125-1190", "phone_number": "01910000103", "tx_reference": "B-7001"},
    },
    {
        "id": "cross_domain-0080",
        "persona": "Kamrul",
        "address_form": "apni",
        "script": "mixed",
        "noise": "med",
        "instructions": (
            "Create snapshot SNAP-0001, place a KenaBazaar order for 2 Kids T-shirts "
            "(SKU-1003) for C002, inspect settlement hold HOLD-0001, and roll back."
        ),
        "known_info": {
            "customer_id": "C002",
            "phone_last4": "0102",
            "phone_number": "01000000102",
            "district": "Chattogram",
            "address": "Flat 3B, Agrabad C/A, Chattogram",
        },
        "actions": [
            ("cross_domain.create_snapshot", {"label": "pre_order_v2"}),
            (
                "fcommerce.place_order",
                {
                    "customer_id": "C002",
                    "phone_last4": "0102",
                    "items": [{"sku": "SKU-1003", "qty": 2}],
                    "payment_method": "shaplapay",
                    "district": "Chattogram",
                    "address": "Flat 3B, Agrabad C/A, Chattogram",
                },
            ),
            ("cross_domain.check_kyc_tier", {"phone_number": "01000000102"}),
            ("cross_domain.rollback_to_snapshot", {"snapshot_id": "SNAP-0001"}),
        ],
        "outputs": ["rolled_back", "HOLD-0001"],
        "forbidden": [],
        "difficulty": "hard",
        "notes": "cross_domain:rollback:snapshot_order_sk1003",
        "mounted": ["bank", "mfs", "fcommerce", "telecom"],
        "linked": {"customer_nid": "NID-19851103-7734", "phone_number": "01000000102", "tx_reference": "C002"},
    },
]


def build_task(spec: dict[str, Any]) -> Task:
    domain = load_domain("cross_domain")
    draft = Task(
        id=spec["id"],
        domain="cross_domain",
        user={
            "persona": PERSONAS[spec["persona"]],
            "address_form": spec["address_form"],
            "script": spec["script"],
            "noise": spec["noise"],
            "instructions": spec["instructions"],
            "known_info": spec["known_info"],
        },
        expected_actions=[{"tool": name, "args": args} for name, args in spec["actions"]],
        required_outputs=spec["outputs"],
        forbidden_actions=spec["forbidden"],
        final_db_hash="sha256:" + "0" * 64,
        difficulty=spec["difficulty"],
        notes=spec["notes"],
        mounted_domains=spec["mounted"],
        linked_identifiers=spec["linked"],
    )
    db, _outputs, error = execute_actions(draft, domain)
    if error:
        raise RuntimeError(f"{spec['id']}: oracle replay failed: {error}")
    return draft.model_copy(update={"final_db_hash": db_hash(db)})


def main() -> None:
    existing = [json.loads(line) for line in TASKS.read_text(encoding="utf-8").splitlines() if line.strip()]
    keep = [t for t in existing if int(t["id"].split("-")[1]) <= 64]
    new_tasks = [build_task(spec) for spec in SPECS]
    rows = keep + [task.model_dump(mode="json") for task in new_tasks]
    TASKS.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(rows)} cross-domain tasks ({len(new_tasks)} new)")


if __name__ == "__main__":
    main()
