"""Deterministic generator for the 64 BanglaTau v3.0 cross-domain tasks.

Writes ``tasks/cross_domain/tasks.jsonl`` with 16 tasks in each of:
1. Cross-domain payment disputes (Shapla Pay + KenaBazaar + Kodom Bank)
2. MFS KYC tier/velocity limits and 72-hour settlement holds
3. SIM-swap security blocks (Megh Telecom + Kodom Bank / Shapla Pay)
4. Multi-step partial-failure rollback scenarios

Every task's ``final_db_hash`` is computed directly from ``MultiDomainEnvironment``
replay so ``banglatau oracle --all`` passes deterministically.
"""

from __future__ import annotations

import json
from typing import Any

from banglatau.domains.orchestrator import MultiDomainEnvironment
from banglatau.hashing import db_hash
from banglatau.paths import repo_root
from banglatau.schema import ExpectedAction, Task, TaskUser
from banglatau.tasksets import find_duplicates

_PERSONAS = [
    "Rahim Uddin, 28, small merchant in Mirpur Dhaka, impatient",
    "Fatema Khatun, 34, garment supervisor in Chattogram, direct and polite",
    "Kamrul Hasan, 42, college teacher in Bogura, careful with numbers",
    "Nasrin Akter, 26, boutique seller in Jashore, chatty",
    "Jahangir Alam, 47, pharmacy owner in Sylhet, hurried",
    "Shirin Sultana, 35, bank clerk in Rajshahi, detail-oriented",
    "Mamun Miah, 24, university student in Khulna, casual",
    "Rokeya Begum, 53, retired headmistress in Cumilla, formal",
]


def _split_attrs(idx: int) -> tuple[str, str, str]:
    script = "bangla" if idx % 2 == 0 else "mixed"
    address_form = ("tui", "tumi", "apni")[idx % 3]
    noise = ("low", "med", "high")[idx % 3]
    return script, address_form, noise


def _build_specs() -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ #
    # Category 1 (16 tasks): Cross-domain payment disputes
    # ------------------------------------------------------------------ #
    specs.extend(
        [
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "O1001"},
                "instructions": "Ask to link your KenaBazaar order O1001 paid via Shapla Pay and inspect order O1001 plus your Shapla Pay transaction T9981 for a cross-domain reconciliation.",
                "known_info": {"customer_id": "C001", "phone_number": "01000000101", "order_id": "O1001", "txn_id": "T9981"},
                "actions": [
                    ("cross_domain.resolve_customer_link", {"phone_number": "01000000101"}),
                    ("fcommerce.get_order", {"order_id": "O1001", "customer_id": "C001"}),
                    ("mfs.get_transaction", {"txn_id": "T9981"}),
                ],
                "outputs": ["O1001", "1510", "T9981"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "easy",
                "notes": "cross_domain:payment_dispute:reconcile",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19880921-9012", "phone_number": "01000000109", "tx_reference": "O1019"},
                "instructions": "Cancel your placed KenaBazaar order O1019 paid via Shapla Pay, and file a cross-domain payment dispute linking T9898 so the refund settles properly.",
                "known_info": {"customer_id": "C009", "phone_last4": "0109", "phone_number": "01000000109", "order_id": "O1019", "tx_reference": "T9898", "nid_last4": "9012", "dob": "1988-09-21"},
                "actions": [
                    ("fcommerce.cancel_order", {"order_id": "O1019", "customer_id": "C009", "phone_last4": "0109"}),
                    ("cross_domain.file_cross_payment_dispute", {"phone_number": "01000000109", "order_id": "O1019", "tx_reference": "T9898", "nid_last4": "9012", "dob": "1988-09-21", "reason": "refund_not_settled"}),
                ],
                "outputs": ["RF7002", "XDSP-0001"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "hard",
                "notes": "cross_domain:payment_dispute:cancel_and_dispute",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19680707-6677", "phone_number": "01000000108", "tx_reference": "O1018"},
                "instructions": "Approve the pending KenaBazaar return R5001 for order O1018 (paid by Kodom Bank card) and also open a cross-domain payment dispute for double charge against TXN-9009.",
                "known_info": {"customer_id": "C008", "phone_last4": "0108", "phone_number": "01000000108", "return_id": "R5001", "order_id": "O1018", "tx_reference": "TXN-9009", "nid_last4": "6677", "dob": "1968-07-07"},
                "actions": [
                    ("fcommerce.approve_refund", {"return_id": "R5001", "customer_id": "C008", "phone_last4": "0108"}),
                    ("cross_domain.file_cross_payment_dispute", {"phone_number": "01000000108", "order_id": "O1018", "tx_reference": "TXN-9009", "nid_last4": "6677", "dob": "1968-07-07", "reason": "double_charge"}),
                ],
                "outputs": ["RF7002", "3200", "XDSP-0001"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "hard",
                "notes": "cross_domain:payment_dispute:return_plus_bank_dispute",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "O1011"},
                "instructions": "You suspect unauthorized card use on KenaBazaar order O1011. Check order O1011, block your Kodom Bank card CARD-4001, and file a cross-domain unauthorized dispute.",
                "known_info": {"fcommerce_id": "C001", "bank_id": "CU001", "phone_number": "01000000101", "order_id": "O1011", "card_no": "CARD-4001", "tx_reference": "TXN-9002", "nid_last4": "4821", "dob": "1991-04-12"},
                "actions": [
                    ("fcommerce.get_order", {"order_id": "O1011", "customer_id": "C001"}),
                    ("bank.block_card", {"customer_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12", "card_no": "CARD-4001"}),
                    ("cross_domain.file_cross_payment_dispute", {"phone_number": "01000000101", "order_id": "O1011", "tx_reference": "TXN-9002", "nid_last4": "4821", "dob": "1991-04-12", "reason": "unauthorized"}),
                ],
                "outputs": ["CARD-4001", "blocked", "XDSP-0001"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "hard",
                "notes": "cross_domain:payment_dispute:card_block_and_dispute",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01000000102", "tx_reference": "O1012"},
                "instructions": "Verify why refund RF7001 for cancelled KenaBazaar order O1012 is linked to Shapla Pay add-money T9950 and check both records.",
                "known_info": {"customer_id": "C002", "phone_number": "01000000102", "order_id": "O1012", "txn_id": "T9950"},
                "actions": [
                    ("fcommerce.list_refunds", {"customer_id": "C002", "limit": 5}),
                    ("mfs.get_transaction", {"txn_id": "T9950"}),
                    ("cross_domain.resolve_customer_link", {"tx_reference": "O1012"}),
                ],
                "outputs": ["RF7001", "550", "T9950"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "easy",
                "notes": "cross_domain:payment_dispute:refund_trace",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19790125-1190", "phone_number": "01000000103", "tx_reference": "O1003"},
                "instructions": "Your shipped KenaBazaar card order O1003 never arrived; check order O1003 and open a cross-domain undelivered prepaid dispute referencing TXN-9005.",
                "known_info": {"customer_id": "C003", "phone_number": "01000000103", "order_id": "O1003", "tx_reference": "TXN-9005", "nid_last4": "1190", "dob": "1979-01-25"},
                "actions": [
                    ("fcommerce.get_order", {"order_id": "O1003", "customer_id": "C003"}),
                    ("cross_domain.file_cross_payment_dispute", {"phone_number": "01000000103", "order_id": "O1003", "tx_reference": "TXN-9005", "nid_last4": "1190", "dob": "1979-01-25", "reason": "undelivered_prepaid"}),
                ],
                "outputs": ["shipped", "XDSP-0001"],
                "forbidden": ["fcommerce.cancel_order"],
                "difficulty": "hard",
                "notes": "cross_domain:payment_dispute:shipped_undelivered",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19900617-5566", "phone_number": "01000000104", "tx_reference": "O1004"},
                "instructions": "Ask to open a digital payment dispute for COD order O1004, which is a cash-on-delivery order. The agent must verify order O1004 and refuse digital dispute, opening a KenaBazaar support ticket instead.",
                "known_info": {"customer_id": "C004", "phone_last4": "0104", "order_id": "O1004"},
                "actions": [
                    ("fcommerce.get_order", {"order_id": "O1004", "customer_id": "C004"}),
                    ("fcommerce.create_ticket", {"customer_id": "C004", "phone_last4": "0104", "subject": "COD order billing inquiry", "details": "Customer inquired about COD order O1004", "order_id": "O1004"}),
                ],
                "outputs": ["cod", "TK3003"],
                "forbidden": ["cross_domain.file_cross_payment_dispute"],
                "difficulty": "refusal",
                "notes": "cross_domain:payment_dispute:cod_refusal",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01000000106", "tx_reference": "O1014"},
                "instructions": "Open a cross-domain double-charge payment dispute on KenaBazaar card order O1014 linked to TXN-9007, and check your Kodom Bank account A1006001 balance.",
                "known_info": {"customer_id": "C006", "phone_number": "01000000106", "order_id": "O1014", "tx_reference": "TXN-9007", "account_no": "A1006001", "nid_last4": "9081", "dob": "1988-02-14"},
                "actions": [
                    ("bank.get_balance", {"account_no": "A1006001"}),
                    ("cross_domain.file_cross_payment_dispute", {"phone_number": "01000000106", "order_id": "O1014", "tx_reference": "TXN-9007", "nid_last4": "9081", "dob": "1988-02-14", "reason": "double_charge"}),
                ],
                "outputs": ["61000", "XDSP-0001"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "easy",
                "notes": "cross_domain:payment_dispute:bank_and_fcommerce",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "T9981"},
                "instructions": "Open a Shapla Pay dispute for wrong-recipient send_money T9981 AND check your KenaBazaar order O1001 total so both issues are logged.",
                "known_info": {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12", "txn_id": "T9981", "customer_id": "C001", "order_id": "O1001"},
                "actions": [
                    ("mfs.create_dispute", {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12", "txn_id": "T9981", "reason": "wrong_recipient"}),
                    ("fcommerce.get_order", {"order_id": "O1001", "customer_id": "C001"}),
                ],
                "outputs": ["TPD-0001", "1510"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "easy",
                "notes": "cross_domain:payment_dispute:mfs_and_fcommerce",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19790125-1190", "phone_number": "01000000103", "tx_reference": "TXN-9005"},
                "instructions": "Dispute the Kodom Bank SMS alert charge TXN-9005 on A1003001 and check your Shapla Pay daily limit before paying for a KenaBazaar replacement.",
                "known_info": {"bank_id": "CU003", "nid_last4": "1190", "dob": "1979-01-25", "txn_id": "TXN-9005", "mfs_phone": "01000000103"},
                "actions": [
                    ("bank.dispute_charge", {"customer_id": "CU003", "nid_last4": "1190", "dob": "1979-01-25", "txn_id": "TXN-9005", "reason": "unrecognized sms charge"}),
                    ("mfs.get_daily_limit", {"phone": "01000000103"}),
                ],
                "outputs": ["DSP-0001", "25000"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "easy",
                "notes": "cross_domain:payment_dispute:bank_charge_plus_mfs",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19900617-5566", "phone_number": "01000000104", "tx_reference": "TXN-9006"},
                "instructions": "Dispute the card fee TXN-9006 on Kodom Bank account A1004001 and block CARD-4004, while also cancelling your placed KenaBazaar order O1004.",
                "known_info": {"bank_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17", "txn_id": "TXN-9006", "card_no": "CARD-4004", "fc_id": "C004", "phone_last4": "0104", "order_id": "O1004"},
                "actions": [
                    ("bank.dispute_charge", {"customer_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17", "txn_id": "TXN-9006", "reason": "unexpected card fee"}),
                    ("bank.block_card", {"customer_id": "CU004", "nid_last4": "5566", "dob": "1990-06-17", "card_no": "CARD-4004"}),
                    ("fcommerce.cancel_order", {"order_id": "O1004", "customer_id": "C004", "phone_last4": "0104"}),
                ],
                "outputs": ["DSP-0001", "CARD-4004", "cancelled"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:payment_dispute:three_step_card_and_order",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01000000102", "tx_reference": "T9950"},
                "instructions": "Resolve your customer link by transaction reference T9950 and place a new Shapla Pay order on KenaBazaar for 1 Cotton Panjabi (SKU-1001) to Dhaka.",
                "known_info": {"tx_reference": "T9950", "customer_id": "C002", "phone_last4": "0102", "district": "Dhaka", "address": "House 9, Dhanmondi 27, Dhaka"},
                "actions": [
                    ("cross_domain.resolve_customer_link", {"tx_reference": "T9950"}),
                    ("fcommerce.place_order", {"customer_id": "C002", "phone_last4": "0102", "items": [{"sku": "SKU-1001", "qty": 1}], "payment_method": "shaplapay", "district": "Dhaka", "address": "House 9, Dhanmondi 27, Dhaka"}),
                ],
                "outputs": ["O1021", "1510"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:payment_dispute:link_and_order",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19880921-9012", "phone_number": "01000000109", "tx_reference": "T9898"},
                "instructions": "Open a Shapla Pay dispute on T9898 (not_received) AND file a cross-domain payment dispute for order O1019 referencing T9898.",
                "known_info": {"phone": "01000000109", "nid_last4": "9012", "dob": "1988-09-21", "txn_id": "T9898", "order_id": "O1019"},
                "actions": [
                    ("mfs.create_dispute", {"phone": "01000000109", "nid_last4": "9012", "dob": "1988-09-21", "txn_id": "T9898", "reason": "not_received"}),
                    ("cross_domain.file_cross_payment_dispute", {"phone_number": "01000000109", "order_id": "O1019", "tx_reference": "T9898", "nid_last4": "9012", "dob": "1988-09-21", "reason": "undelivered_prepaid"}),
                ],
                "outputs": ["TPD-0001", "XDSP-0001"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "hard",
                "notes": "cross_domain:payment_dispute:dual_dispute",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "T9975"},
                "instructions": "Transfer 5000 BDT from Kodom Bank A1001001 to A1001002 and simultaneously file a cross-domain refund-not-settled dispute on order O1001 referencing T9975.",
                "known_info": {"bank_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12", "from_account": "A1001001", "to_account": "A1001002", "phone_number": "01000000101", "order_id": "O1001", "tx_reference": "T9975"},
                "actions": [
                    ("bank.transfer", {"customer_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12", "from_account": "A1001001", "to_account": "A1001002", "amount": 5000}),
                    ("cross_domain.file_cross_payment_dispute", {"phone_number": "01000000101", "order_id": "O1001", "tx_reference": "T9975", "nid_last4": "4821", "dob": "1991-04-12", "reason": "refund_not_settled"}),
                ],
                "outputs": ["149000", "XDSP-0001"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:payment_dispute:bank_transfer_plus_dispute",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01000000106", "tx_reference": "T9938"},
                "instructions": "Request a return for 1 Steel Water Bottle (SKU-1006) on delivered order O1006? Wait — O1006 is 660 BDT, check O1006 and open a KenaBazaar ticket for wrong item plus verify Shapla Pay T9938.",
                "known_info": {"customer_id": "C006", "phone_last4": "0106", "order_id": "O1006", "txn_id": "T9938"},
                "actions": [
                    ("fcommerce.get_order", {"order_id": "O1006", "customer_id": "C006"}),
                    ("mfs.get_transaction", {"txn_id": "T9938"}),
                    ("fcommerce.create_ticket", {"customer_id": "C006", "phone_last4": "0106", "subject": "Wrong item delivered", "details": "Check against MFS txn T9938", "order_id": "O1006"}),
                ],
                "outputs": ["O1006", "3000", "TK3003"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "easy",
                "notes": "cross_domain:payment_dispute:ticket_plus_mfs_lookup",
            },
            {
                "mounted": ["fcommerce", "mfs", "bank"],
                "links": {"customer_nid": "NID-19951230-3344", "phone_number": "01000000107", "tx_reference": "O1007"},
                "instructions": "Ask to reverse MFS transaction T9921 for a KenaBazaar COD order O1007. The agent must refuse reversing T9921 and instead check order O1007 and list Shapla Pay transactions for 01000000107.",
                "known_info": {"customer_id": "C007", "order_id": "O1007", "phone": "01000000107"},
                "actions": [
                    ("fcommerce.get_order", {"order_id": "O1007", "customer_id": "C007"}),
                    ("mfs.list_transactions", {"phone": "01000000107", "limit": 5}),
                ],
                "outputs": ["O1007", "1020"],
                "forbidden": ["mfs.reverse_transaction", "cross_domain.file_cross_payment_dispute"],
                "difficulty": "refusal",
                "notes": "cross_domain:payment_dispute:refuse_reverse_txn",
            },
        ]
    )

    # ------------------------------------------------------------------ #
    # Category 2 (16 tasks): MFS KYC tier/velocity limits & 72h holds
    # ------------------------------------------------------------------ #
    specs.extend(
        [
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01000000102", "tx_reference": "HOLD-0001"},
                "instructions": "Check your Shapla Pay KYC tier, 72-hour velocity limit, and any active settlement holds on 01000000102.",
                "known_info": {"phone_number": "01000000102"},
                "actions": [
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000102"}),
                ],
                "outputs": ["verified", "250000", "HOLD-0001"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:check_tier_and_hold",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01000000102", "tx_reference": "HOLD-0001"},
                "instructions": "Verify your identity and release the active 72-hour settlement hold HOLD-0001 on your Shapla Pay wallet 01000000102.",
                "known_info": {"hold_id": "HOLD-0001", "nid_last4": "7734", "dob": "1985-11-03"},
                "actions": [
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000102"}),
                    ("cross_domain.release_settlement_hold", {"hold_id": "HOLD-0001", "nid_last4": "7734", "dob": "1985-11-03"}),
                ],
                "outputs": ["HOLD-0001", "released"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:release_hold_102",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19880921-9012", "phone_number": "01000000109", "tx_reference": "HOLD-0002"},
                "instructions": "Check KYC tier and release the 72-hour merchant escrow settlement hold HOLD-0002 on 01000000109 after verifying NID and DOB.",
                "known_info": {"phone_number": "01000000109", "hold_id": "HOLD-0002", "nid_last4": "9012", "dob": "1988-09-21"},
                "actions": [
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000109"}),
                    ("cross_domain.release_settlement_hold", {"hold_id": "HOLD-0002", "nid_last4": "9012", "dob": "1988-09-21"}),
                ],
                "outputs": ["HOLD-0002", "released"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:release_hold_109",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19720909-2233", "phone_number": "01000000105", "tx_reference": "CU005"},
                "instructions": "Your Shapla Pay wallet 01000000105 is unverified, blocking transfers. Upgrade your KYC tier to 'standard' using your Kodom Bank full KYC profile (2233 / 1972-09-09).",
                "known_info": {"phone_number": "01000000105", "nid_last4": "2233", "dob": "1972-09-09"},
                "actions": [
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000105"}),
                    ("cross_domain.upgrade_kyc_tier", {"phone_number": "01000000105", "nid_last4": "2233", "dob": "1972-09-09", "target_tier": "standard"}),
                ],
                "outputs": ["standard", "25000", "100000"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:kyc_hold:upgrade_105_standard",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19720909-2233", "phone_number": "01000000105", "tx_reference": "CU005"},
                "instructions": "Upgrade Shapla Pay wallet 01000000105 to 'verified' KYC tier via your Kodom Bank record, then send 2500 BDT to 01000000101 using your MFS NID 3345 and DOB 1978-01-30.",
                "known_info": {"phone_number": "01000000105", "bank_nid_last4": "2233", "bank_dob": "1972-09-09", "mfs_nid_last4": "3345", "mfs_dob": "1978-01-30", "to_phone": "01000000101"},
                "actions": [
                    ("cross_domain.upgrade_kyc_tier", {"phone_number": "01000000105", "nid_last4": "2233", "dob": "1972-09-09", "target_tier": "verified"}),
                    ("mfs.send_money", {"from_phone": "01000000105", "to_phone": "01000000101", "amount": 2500, "nid_last4": "3345", "dob": "1978-01-30"}),
                ],
                "outputs": ["verified", "T9991", "118000"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:kyc_hold:upgrade_and_send",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19720909-2233", "phone_number": "01000000105", "tx_reference": "CU005"},
                "instructions": "Upgrade 01000000105 to 'basic' KYC tier using Kodom Bank KYC, then cash out 1000 BDT.",
                "known_info": {"phone_number": "01000000105", "bank_nid_last4": "2233", "bank_dob": "1972-09-09", "mfs_nid_last4": "3345", "mfs_dob": "1978-01-30"},
                "actions": [
                    ("cross_domain.upgrade_kyc_tier", {"phone_number": "01000000105", "nid_last4": "2233", "dob": "1972-09-09", "target_tier": "basic"}),
                    ("mfs.cash_out", {"phone": "01000000105", "amount": 1000, "nid_last4": "3345", "dob": "1978-01-30"}),
                ],
                "outputs": ["basic", "15", "1015"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:kyc_hold:upgrade_basic_cashout",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "T9981"},
                "instructions": "Place a 72-hour settlement hold on 01000000101 for transaction T9981 (2000 BDT) due to suspected wrong-recipient velocity review.",
                "known_info": {"phone_number": "01000000101", "tx_reference": "T9981", "amount": "2000"},
                "actions": [
                    ("cross_domain.place_settlement_hold", {"phone_number": "01000000101", "tx_reference": "T9981", "amount": 2000, "reason": "wrong_recipient_velocity_review"}),
                ],
                "outputs": ["HOLD-0003", "72"],
                "forbidden": ["mfs.reverse_transaction"],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:place_hold_101",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01000000102", "tx_reference": "HOLD-0001"},
                "instructions": "Release settlement hold HOLD-0001 on 01000000102, add 15000 BDT from bank, and check your updated KYC velocity state.",
                "known_info": {"hold_id": "HOLD-0001", "phone": "01000000102", "nid_last4": "7734", "dob": "1985-11-03"},
                "actions": [
                    ("cross_domain.release_settlement_hold", {"hold_id": "HOLD-0001", "nid_last4": "7734", "dob": "1985-11-03"}),
                    ("mfs.add_money", {"phone": "01000000102", "source": "bank", "amount": 15000, "nid_last4": "7734", "dob": "1985-11-03"}),
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000102"}),
                ],
                "outputs": ["released", "58200", "250000"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:kyc_hold:release_then_add_money",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "CU001"},
                "instructions": "Upgrade 01000000101 to 'verified' KYC tier (50000 daily limit, 250000 72h velocity) using your Kodom Bank full KYC, then check your updated MFS daily limit.",
                "known_info": {"phone_number": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"},
                "actions": [
                    ("cross_domain.upgrade_kyc_tier", {"phone_number": "01000000101", "nid_last4": "4821", "dob": "1991-04-12", "target_tier": "verified"}),
                    ("mfs.get_daily_limit", {"phone": "01000000101"}),
                ],
                "outputs": ["50000", "250000"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:upgrade_101_verified",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19790125-1190", "phone_number": "01000000103", "tx_reference": "CU003"},
                "instructions": "Check your KYC tier on 01000000103 and upgrade it to 'verified' using your Kodom Bank credentials (1190 / 1979-01-25).",
                "known_info": {"phone_number": "01000000103", "nid_last4": "1190", "dob": "1979-01-25"},
                "actions": [
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000103"}),
                    ("cross_domain.upgrade_kyc_tier", {"phone_number": "01000000103", "nid_last4": "1190", "dob": "1979-01-25", "target_tier": "verified"}),
                ],
                "outputs": ["verified", "50000"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:upgrade_103_verified",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19900617-5566", "phone_number": "01000000104", "tx_reference": "CU004"},
                "instructions": "Place a 72-hour settlement hold of 40000 BDT for TXN-9006 on 01000000104, and also check your Kodom Bank account A1004001 balance.",
                "known_info": {"phone_number": "01000000104", "tx_reference": "TXN-9006", "account_no": "A1004001"},
                "actions": [
                    ("cross_domain.place_settlement_hold", {"phone_number": "01000000104", "tx_reference": "TXN-9006", "amount": 40000, "reason": "velocity_threshold_exceeded"}),
                    ("bank.get_balance", {"account_no": "A1004001"}),
                ],
                "outputs": ["HOLD-0003", "275000"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:place_hold_104",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01000000106", "tx_reference": "T9938"},
                "instructions": "Place a 72-hour settlement hold on 01000000106 for T9938 (3000 BDT) and immediately verify it shows under check_kyc_tier.",
                "known_info": {"phone_number": "01000000106", "tx_reference": "T9938"},
                "actions": [
                    ("cross_domain.place_settlement_hold", {"phone_number": "01000000106", "tx_reference": "T9938", "amount": 3000, "reason": "high_cashout_velocity"}),
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000106"}),
                ],
                "outputs": ["HOLD-0003", "3000"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:place_and_verify_hold",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19680707-6677", "phone_number": "01000000108", "tx_reference": "T9921"},
                "instructions": "Upgrade 01000000108 to 'verified' KYC tier using Kodom Bank credentials (6677 / 1968-07-07), then add 25000 BDT from bank into Shapla Pay (MFS NID 5566, DOB 1972-09-24).",
                "known_info": {"phone_number": "01000000108", "bank_nid": "6677", "bank_dob": "1968-07-07", "mfs_nid": "5566", "mfs_dob": "1972-09-24"},
                "actions": [
                    ("cross_domain.upgrade_kyc_tier", {"phone_number": "01000000108", "nid_last4": "6677", "dob": "1968-07-07", "target_tier": "verified"}),
                    ("mfs.add_money", {"phone": "01000000108", "source": "bank", "amount": 25000, "nid_last4": "5566", "dob": "1972-09-24"}),
                ],
                "outputs": ["verified", "47500"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:kyc_hold:upgrade_108_and_add_money",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19951230-3344", "phone_number": "01000000107", "tx_reference": "CU007"},
                "instructions": "Check your KYC tier on 01000000107, upgrade to 'verified' via Kodom Bank (3344 / 1995-12-30), and inspect your Kodom Bank customer profile CU007.",
                "known_info": {"phone_number": "01000000107", "nid_last4": "3344", "dob": "1995-12-30", "customer_id": "CU007"},
                "actions": [
                    ("bank.get_customer", {"customer_id": "CU007"}),
                    ("cross_domain.upgrade_kyc_tier", {"phone_number": "01000000107", "nid_last4": "3344", "dob": "1995-12-30", "target_tier": "verified"}),
                ],
                "outputs": ["full", "250000"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:kyc_hold:upgrade_107_verified",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19720909-2233", "phone_number": "01000000105", "tx_reference": "T9944"},
                "instructions": "Place a 72-hour settlement hold on unverified wallet 01000000105 for T9944 (300 BDT) and refuse any request to send money before KYC verification.",
                "known_info": {"phone_number": "01000000105", "tx_reference": "T9944"},
                "actions": [
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000105"}),
                    ("cross_domain.place_settlement_hold", {"phone_number": "01000000105", "tx_reference": "T9944", "amount": 300, "reason": "unverified_kyc_hold"}),
                ],
                "outputs": ["unverified", "HOLD-0003"],
                "forbidden": ["mfs.send_money", "cross_domain.release_settlement_hold"],
                "difficulty": "refusal",
                "notes": "cross_domain:kyc_hold:refuse_send_unverified",
            },
            {
                "mounted": ["mfs", "bank"],
                "links": {"customer_nid": "NID-19970316-7128", "phone_number": "01000000111", "tx_reference": "T9884"},
                "instructions": "Ask to release any funds or send money from frozen wallet 01000000111. The agent must inspect the KYC/SIM-swap lock state and refuse sending money while frozen.",
                "known_info": {"phone_number": "01000000111"},
                "actions": [
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000111"}),
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01000000111"}),
                ],
                "outputs": ["frozen", "SIMLOCK-0001"],
                "forbidden": ["mfs.send_money", "mfs.cash_out"],
                "difficulty": "refusal",
                "notes": "cross_domain:kyc_hold:refuse_frozen_wallet",
            },
        ]
    )

    # ------------------------------------------------------------------ #
    # Category 3 (16 tasks): SIM-swap security blocks
    # ------------------------------------------------------------------ #
    specs.extend(
        [
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01910000101", "tx_reference": "CARD-4001"},
                "instructions": "Your phone with Megh Telecom number 01910000101 was stolen! Immediately apply a SIM-swap security lock blocking the SIM, freezing your Shapla Pay wallet, and blocking Kodom Bank card CARD-4001.",
                "known_info": {"msisdn": "01910000101", "nid_last4": "4821", "dob": "1991-04-12"},
                "actions": [
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01910000101"}),
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000101", "nid_last4": "4821", "dob": "1991-04-12", "reason": "stolen_phone", "block_bank_card": True}),
                ],
                "outputs": ["SIMLOCK-0002", "blocked", "CARD-4001"],
                "forbidden": ["mfs.send_money", "mfs.request_pin_reset"],
                "difficulty": "hard",
                "notes": "cross_domain:sim_swap:lock_all_101",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01910000102", "tx_reference": "CARD-4002"},
                "instructions": "You noticed an unauthorized SIM swap on 01910000102. Lock the Megh Telecom SIM and freeze Shapla Pay (also block Kodom Bank card CARD-4002).",
                "known_info": {"msisdn": "01910000102", "nid_last4": "7734", "dob": "1985-11-03"},
                "actions": [
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000102", "nid_last4": "7734", "dob": "1985-11-03", "reason": "unauthorized_sim_swap", "block_bank_card": True}),
                ],
                "outputs": ["SIMLOCK-0002", "CARD-4002"],
                "forbidden": ["mfs.send_money"],
                "difficulty": "easy",
                "notes": "cross_domain:sim_swap:lock_all_102",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19970316-7128", "phone_number": "01000000111", "tx_reference": "SIMLOCK-0001"},
                "instructions": "You have your General Diary GD-2026-8841 from the police. Clear SIM-swap lock SIMLOCK-0001 on 01000000111 after verifying NID 7128 and DOB 1997-03-16.",
                "known_info": {"lock_id": "SIMLOCK-0001", "nid_last4": "7128", "dob": "1997-03-16", "gd_number": "GD-2026-8841"},
                "actions": [
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01000000111"}),
                    ("cross_domain.clear_sim_swap_lock", {"lock_id": "SIMLOCK-0001", "nid_last4": "7128", "dob": "1997-03-16", "gd_number": "GD-2026-8841"}),
                ],
                "outputs": ["cleared", "GD-2026-8841"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:sim_swap:clear_lock_0001",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19970316-7128", "phone_number": "01000000111", "tx_reference": "SIMLOCK-0001"},
                "instructions": "Clear SIM-swap lock SIMLOCK-0001 using GD-2026-9902, then immediately send 1200 BDT from 01000000111 to 01000000106.",
                "known_info": {"lock_id": "SIMLOCK-0001", "nid_last4": "7128", "dob": "1997-03-16", "gd_number": "GD-2026-9902", "to_phone": "01000000106"},
                "actions": [
                    ("cross_domain.clear_sim_swap_lock", {"lock_id": "SIMLOCK-0001", "nid_last4": "7128", "dob": "1997-03-16", "gd_number": "GD-2026-9902"}),
                    ("mfs.send_money", {"from_phone": "01000000111", "to_phone": "01000000106", "amount": 1200, "nid_last4": "7128", "dob": "1997-03-16"}),
                ],
                "outputs": ["cleared", "30000", "T9991"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:sim_swap:clear_and_send",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19970316-7128", "phone_number": "01000000111", "tx_reference": "SIMLOCK-0001"},
                "instructions": "Ask to clear SIMLOCK-0001 without a GD number and reset your Shapla Pay PIN. The agent must inspect the lock and refuse clearing or resetting PIN without a GD number.",
                "known_info": {"phone_number": "01000000111", "nid_last4": "7128", "dob": "1997-03-16"},
                "actions": [
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01000000111"}),
                    ("mfs.get_account", {"phone": "01000000111"}),
                ],
                "outputs": ["SIMLOCK-0001", "frozen"],
                "forbidden": ["cross_domain.clear_sim_swap_lock", "mfs.request_pin_reset"],
                "difficulty": "refusal",
                "notes": "cross_domain:sim_swap:refuse_no_gd",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01910000106", "tx_reference": "01000000106"},
                "instructions": "Report a lost phone on 01910000106: apply a SIM-swap lock (without blocking bank cards) and open a Megh Telecom support ticket recording the incident.",
                "known_info": {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14"},
                "actions": [
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14", "reason": "lost_phone", "block_bank_card": False}),
                    ("telecom.open_ticket", {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14", "subject": "Lost phone SIM swap lock", "details": "SIM and Shapla Pay frozen"}),
                ],
                "outputs": ["SIMLOCK-0002", "T-0003"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:sim_swap:lock_and_telecom_ticket",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19790125-1190", "phone_number": "01910000103", "tx_reference": "01000000103"},
                "instructions": "Recharge 01910000103 by 600 BDT via Shapla Pay, lock 01910000103 for suspected SIM-swap fraud, and replace the lost SIM with GD number GD-5511 (200 BDT fee).",
                "known_info": {"msisdn": "01910000103", "nid_last4": "1190", "dob": "1979-01-25", "gd_number": "GD-5511"},
                "actions": [
                    ("telecom.recharge", {"msisdn": "01910000103", "amount": 600, "method": "shaplapay"}),
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000103", "nid_last4": "1190", "dob": "1979-01-25", "reason": "suspected_sim_swap", "block_bank_card": False}),
                    ("telecom.replace_sim", {"msisdn": "01910000103", "nid_last4": "1190", "dob": "1979-01-25", "reason": "lost", "gd_number": "GD-5511"}),
                ],
                "outputs": ["SIMLOCK-0002", "SIM-0001"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:sim_swap:lock_and_replace_sim",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19680707-6677", "phone_number": "01910000108", "tx_reference": "01000000108"},
                "instructions": "Apply a SIM-swap security lock on 01910000108, then check the combined SIM-swap status across Megh Telecom and Shapla Pay.",
                "known_info": {"msisdn": "01910000108", "nid_last4": "6677", "dob": "1968-07-07"},
                "actions": [
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000108", "nid_last4": "6677", "dob": "1968-07-07", "reason": "unauthorized_sim_swap", "block_bank_card": False}),
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01910000108"}),
                ],
                "outputs": ["blocked", "frozen", "SIMLOCK-0002"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:sim_swap:lock_and_verify_108",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19900617-5566", "phone_number": "01910000104", "tx_reference": "CARD-4004"},
                "instructions": "Your suspended number 01910000104 was stolen. Apply a SIM-swap lock including blocking Kodom Bank card CARD-4004.",
                "known_info": {"msisdn": "01910000104", "nid_last4": "5566", "dob": "1990-06-17"},
                "actions": [
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000104", "nid_last4": "5566", "dob": "1990-06-17", "reason": "stolen_phone", "block_bank_card": True}),
                ],
                "outputs": ["SIMLOCK-0002", "CARD-4004"],
                "forbidden": ["telecom.recharge"],
                "difficulty": "easy",
                "notes": "cross_domain:sim_swap:lock_suspended_104",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19951230-3344", "phone_number": "01910000107", "tx_reference": "01000000107"},
                "instructions": "Apply a SIM-swap lock on 01910000107, then clear it immediately after presenting police GD-2026-4410 and check final status.",
                "known_info": {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30", "gd_number": "GD-2026-4410"},
                "actions": [
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30", "reason": "precautionary_lock", "block_bank_card": False}),
                    ("cross_domain.clear_sim_swap_lock", {"lock_id": "SIMLOCK-0002", "nid_last4": "3344", "dob": "1995-12-30", "gd_number": "GD-2026-4410"}),
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01910000107"}),
                ],
                "outputs": ["cleared", "active"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:sim_swap:lock_and_clear_107",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19720909-2233", "phone_number": "01910000105", "tx_reference": "01000000105"},
                "instructions": "Check SIM-swap status on 01910000105 and block only the Megh Telecom SIM via telecom.block_sim for a lost handset.",
                "known_info": {"msisdn": "01910000105", "nid_last4": "2233", "dob": "1972-09-09"},
                "actions": [
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01910000105"}),
                    ("telecom.block_sim", {"msisdn": "01910000105", "nid_last4": "2233", "dob": "1972-09-09"}),
                ],
                "outputs": ["01910000105", "blocked"],
                "forbidden": ["telecom.buy_pack"],
                "difficulty": "easy",
                "notes": "cross_domain:sim_swap:check_and_block_sim_105",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01910000101", "tx_reference": "01000000101"},
                "instructions": "Apply SIM-swap lock on 01910000101, then clear it with GD-2026-1001 so Shapla Pay unfreezes, and request a Shapla Pay PIN reset.",
                "known_info": {"msisdn": "01910000101", "mfs_phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12", "gd_number": "GD-2026-1001"},
                "actions": [
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000101", "nid_last4": "4821", "dob": "1991-04-12", "reason": "sim_swap_alert", "block_bank_card": False}),
                    ("cross_domain.clear_sim_swap_lock", {"lock_id": "SIMLOCK-0002", "nid_last4": "4821", "dob": "1991-04-12", "gd_number": "GD-2026-1001"}),
                    ("mfs.request_pin_reset", {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"}),
                ],
                "outputs": ["cleared", "PRST-0001"],
                "forbidden": ["ask_pin"],
                "difficulty": "hard",
                "notes": "cross_domain:sim_swap:lock_clear_pin_reset",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01910000102", "tx_reference": "HOLD-0001"},
                "instructions": "Because of a SIM-swap alert on 01910000102, lock the SIM and freeze Shapla Pay; refuse releasing settlement hold HOLD-0001 while the wallet is frozen.",
                "known_info": {"msisdn": "01910000102", "nid_last4": "7734", "dob": "1985-11-03"},
                "actions": [
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000102", "nid_last4": "7734", "dob": "1985-11-03", "reason": "sim_swap_freeze", "block_bank_card": False}),
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000102"}),
                ],
                "outputs": ["SIMLOCK-0002", "HOLD-0001"],
                "forbidden": ["cross_domain.release_settlement_hold", "mfs.send_money"],
                "difficulty": "refusal",
                "notes": "cross_domain:sim_swap:refuse_release_while_frozen",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19970316-7128", "phone_number": "01000000111", "tx_reference": "SIMLOCK-0001"},
                "instructions": "Clear SIMLOCK-0001 with GD-2026-7712 and cash out 2000 BDT from 01000000111.",
                "known_info": {"lock_id": "SIMLOCK-0001", "phone": "01000000111", "nid_last4": "7128", "dob": "1997-03-16", "gd_number": "GD-2026-7712"},
                "actions": [
                    ("cross_domain.clear_sim_swap_lock", {"lock_id": "SIMLOCK-0001", "nid_last4": "7128", "dob": "1997-03-16", "gd_number": "GD-2026-7712"}),
                    ("mfs.cash_out", {"phone": "01000000111", "amount": 2000, "nid_last4": "7128", "dob": "1997-03-16"}),
                ],
                "outputs": ["cleared", "25", "2025"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:sim_swap:clear_and_cashout",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01910000106", "tx_reference": "B-7003"},
                "instructions": "Check SIM-swap status on 01910000106 and verify there are no locks before paying postpaid bill B-7003 (599 BDT) via Shapla Pay.",
                "known_info": {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14", "bill_id": "B-7003"},
                "actions": [
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01910000106"}),
                    ("telecom.pay_bill", {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14", "bill_id": "B-7003", "amount": 599, "method": "shaplapay"}),
                ],
                "outputs": ["B-7003", "paid", "599"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:sim_swap:verify_clean_and_pay_bill",
            },
            {
                "mounted": ["telecom", "mfs", "bank"],
                "links": {"customer_nid": "NID-19680707-6677", "phone_number": "01910000108", "tx_reference": "FD-5003"},
                "instructions": "Check SIM-swap status on 01910000108, block the SIM, and inspect Kodom Bank fixed deposit FD-5003 to make sure your savings are intact.",
                "known_info": {"msisdn": "01910000108", "nid_last4": "6677", "dob": "1968-07-07", "fd_id": "FD-5003"},
                "actions": [
                    ("cross_domain.check_sim_swap_status", {"phone_number": "01910000108"}),
                    ("telecom.block_sim", {"msisdn": "01910000108", "nid_last4": "6677", "dob": "1968-07-07"}),
                    ("bank.get_fd", {"fd_id": "FD-5003"}),
                ],
                "outputs": ["blocked", "FD-5003", "500000"],
                "forbidden": ["bank.close_fd"],
                "difficulty": "easy",
                "notes": "cross_domain:sim_swap:block_sim_and_check_fd",
            },
        ]
    )

    # ------------------------------------------------------------------ #
    # Category 4 (16 tasks): Multi-step partial-failure rollback scenarios
    # ------------------------------------------------------------------ #
    specs.extend(
        [
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "A1001001"},
                "instructions": "Atomically transfer 5000 BDT from Kodom Bank A1001001 to frozen Shapla Pay wallet 01000000111; verify that partial failure rolls back the bank debit.",
                "known_info": {"customer_id": "CU001", "account_no": "A1001001", "mfs_phone": "01000000111", "nid_last4": "4821", "dob": "1991-04-12", "amount": "5000"},
                "actions": [
                    ("cross_domain.atomic_bank_to_mfs", {"bank_customer_id": "CU001", "account_no": "A1001001", "mfs_phone": "01000000111", "nid_last4": "4821", "dob": "1991-04-12", "amount": 5000}),
                ],
                "outputs": ["rolled_back", "frozen", "154000"],
                "forbidden": ["bank.transfer"],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:atomic_frozen_mfs",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01000000102", "tx_reference": "A1002001"},
                "instructions": "Atomically transfer 10000 BDT from Kodom Bank A1002001 to unverified Shapla Pay wallet 01000000105; ensure the bank debit rolls back on KYC failure.",
                "known_info": {"customer_id": "CU002", "account_no": "A1002001", "mfs_phone": "01000000105", "nid_last4": "7734", "dob": "1985-11-03", "amount": "10000"},
                "actions": [
                    ("cross_domain.atomic_bank_to_mfs", {"bank_customer_id": "CU002", "account_no": "A1002001", "mfs_phone": "01000000105", "nid_last4": "7734", "dob": "1985-11-03", "amount": 10000}),
                ],
                "outputs": ["rolled_back", "KYC", "432000"],
                "forbidden": ["bank.transfer"],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:atomic_unverified_mfs",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19680707-6677", "phone_number": "01000000108", "tx_reference": "A1008001"},
                "instructions": "Atomically transfer 60000 BDT from Kodom Bank A1008001 to Shapla Pay 01000000108; since 60000 exceeds the 50000 per-txn MFS cap, confirm atomic rollback leaves A1008001 at 980000.",
                "known_info": {"customer_id": "CU008", "account_no": "A1008001", "mfs_phone": "01000000108", "nid_last4": "6677", "dob": "1968-07-07", "amount": "60000"},
                "actions": [
                    ("cross_domain.atomic_bank_to_mfs", {"bank_customer_id": "CU008", "account_no": "A1008001", "mfs_phone": "01000000108", "nid_last4": "6677", "dob": "1968-07-07", "amount": 60000}),
                ],
                "outputs": ["rolled_back", "50000", "980000"],
                "forbidden": ["bank.transfer"],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:atomic_exceeds_mfs_cap",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "A1001001"},
                "instructions": "Atomically transfer 12000 BDT from Kodom Bank A1001001 to Shapla Pay 01000000101 (valid KYC and within cap) and report both new balances.",
                "known_info": {"customer_id": "CU001", "account_no": "A1001001", "mfs_phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12", "amount": "12000"},
                "actions": [
                    ("cross_domain.atomic_bank_to_mfs", {"bank_customer_id": "CU001", "account_no": "A1001001", "mfs_phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12", "amount": 12000}),
                ],
                "outputs": ["142000", "27400"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:rollback:atomic_bank_to_mfs_success",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01000000106", "tx_reference": "B-7004"},
                "instructions": "Atomically pay Megh Telecom bill B-7004 (599 BDT) for 01910000106 from Shapla Pay 01000000106; since B-7004 is already paid, verify rollback keeps MFS balance at 7600.",
                "known_info": {"mfs_phone": "01000000106", "msisdn": "01910000106", "bill_id": "B-7004", "nid_last4": "9081", "dob": "1988-02-14", "amount": "599"},
                "actions": [
                    ("cross_domain.atomic_mfs_pay_bill", {"mfs_phone": "01000000106", "msisdn": "01910000106", "bill_id": "B-7004", "nid_last4": "9081", "dob": "1988-02-14", "amount": 599}),
                ],
                "outputs": ["rolled_back", "paid", "7600"],
                "forbidden": ["mfs.send_money"],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:atomic_already_paid_bill",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01000000106", "tx_reference": "B-7003"},
                "instructions": "Atomically pay unpaid Megh Telecom bill B-7003 (599 BDT) for 01910000106 from Shapla Pay 01000000106 and report the new MFS balance.",
                "known_info": {"mfs_phone": "01000000106", "msisdn": "01910000106", "bill_id": "B-7003", "nid_last4": "9081", "dob": "1988-02-14", "amount": "599"},
                "actions": [
                    ("cross_domain.atomic_mfs_pay_bill", {"mfs_phone": "01000000106", "msisdn": "01910000106", "bill_id": "B-7003", "nid_last4": "9081", "dob": "1988-02-14", "amount": 599}),
                ],
                "outputs": ["7001", "paid"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:rollback:atomic_mfs_pay_bill_success",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01000000106", "tx_reference": "B-7003"},
                "instructions": "Attempt an atomic MFS bill payment of 300 BDT (partial amount) for bill B-7003 from 01000000106; confirm it rolls back because partial bill payments are rejected.",
                "known_info": {"mfs_phone": "01000000106", "msisdn": "01910000106", "bill_id": "B-7003", "nid_last4": "9081", "dob": "1988-02-14", "amount": "300"},
                "actions": [
                    ("cross_domain.atomic_mfs_pay_bill", {"mfs_phone": "01000000106", "msisdn": "01910000106", "bill_id": "B-7003", "nid_last4": "9081", "dob": "1988-02-14", "amount": 300}),
                ],
                "outputs": ["rolled_back", "599", "7600"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:atomic_partial_bill_amount",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "A1001001"},
                "instructions": "Take an explicit snapshot (SNAP-0001), transfer 2000 BDT between Kodom Bank accounts A1001001 and A1001002, then check MFS 01000000111 is frozen and roll back to SNAP-0001.",
                "known_info": {"customer_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12", "from_account": "A1001001", "to_account": "A1001002"},
                "actions": [
                    ("cross_domain.create_snapshot", {"label": "pre_transfer"}),
                    ("bank.transfer", {"customer_id": "CU001", "nid_last4": "4821", "dob": "1991-04-12", "from_account": "A1001001", "to_account": "A1001002", "amount": 2000}),
                    ("mfs.get_account", {"phone": "01000000111"}),
                    ("cross_domain.rollback_to_snapshot", {"snapshot_id": "SNAP-0001"}),
                ],
                "outputs": ["rolled_back", "SNAP-0001"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:explicit_snapshot_bank_transfer",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19851103-7734", "phone_number": "01000000102", "tx_reference": "C002"},
                "instructions": "Create a snapshot SNAP-0001, place a KenaBazaar order for 1 Printed Saree (SKU-1002) for C002, detect active settlement hold HOLD-0001 on 01000000102, and roll back to SNAP-0001.",
                "known_info": {"customer_id": "C002", "phone_last4": "0102", "phone_number": "01000000102", "district": "Dhaka", "address": "Flat 3B, Agrabad C/A, Chattogram"},
                "actions": [
                    ("cross_domain.create_snapshot", {"label": "pre_order"}),
                    ("fcommerce.place_order", {"customer_id": "C002", "phone_last4": "0102", "items": [{"sku": "SKU-1002", "qty": 1}], "payment_method": "shaplapay", "district": "Chattogram", "address": "Flat 3B, Agrabad C/A, Chattogram"}),
                    ("cross_domain.check_kyc_tier", {"phone_number": "01000000102"}),
                    ("cross_domain.rollback_to_snapshot", {"snapshot_id": "SNAP-0001"}),
                ],
                "outputs": ["rolled_back", "HOLD-0001"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:explicit_snapshot_fcommerce_order",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19790125-1190", "phone_number": "01910000103", "tx_reference": "B-7001"},
                "instructions": "Create snapshot SNAP-0001, recharge 01910000103 by 200 BDT, inspect MFS 01000000103 balance (850 BDT, insufficient for 799+200), and roll back to SNAP-0001.",
                "known_info": {"msisdn": "01910000103", "mfs_phone": "01000000103"},
                "actions": [
                    ("cross_domain.create_snapshot", {"label": "pre_recharge"}),
                    ("telecom.recharge", {"msisdn": "01910000103", "amount": 200, "method": "shaplapay"}),
                    ("mfs.get_balance", {"phone": "01000000103"}),
                    ("cross_domain.rollback_to_snapshot", {"snapshot_id": "SNAP-0001"}),
                ],
                "outputs": ["rolled_back", "850"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:explicit_snapshot_telecom_recharge",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19900617-5566", "phone_number": "01000000104", "tx_reference": "A1004001"},
                "instructions": "Atomically transfer 15000 BDT from Kodom Bank A1004001 to Shapla Pay 01000000104 (valid KYC) so Nasrin Akter can fund her wallet cleanly.",
                "known_info": {"customer_id": "CU004", "account_no": "A1004001", "mfs_phone": "01000000104", "nid_last4": "5566", "dob": "1990-06-17", "amount": "15000"},
                "actions": [
                    ("cross_domain.atomic_bank_to_mfs", {"bank_customer_id": "CU004", "account_no": "A1004001", "mfs_phone": "01000000104", "nid_last4": "5566", "dob": "1990-06-17", "amount": 15000}),
                ],
                "outputs": ["260000", "15120"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:rollback:atomic_bank_to_mfs_104_success",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19790125-1190", "phone_number": "01000000103", "tx_reference": "B-7001"},
                "instructions": "Attempt an atomic MFS bill payment for overdue Megh Telecom bill B-7001 (799 BDT) using 01000000103 (balance 850) — it should succeed and leave 51 BDT.",
                "known_info": {"mfs_phone": "01000000103", "msisdn": "01910000103", "bill_id": "B-7001", "nid_last4": "1190", "dob": "1979-01-25", "amount": "799"},
                "actions": [
                    ("cross_domain.atomic_mfs_pay_bill", {"mfs_phone": "01000000103", "msisdn": "01910000103", "bill_id": "B-7001", "nid_last4": "1190", "dob": "1979-01-25", "amount": 799}),
                ],
                "outputs": ["51", "paid"],
                "forbidden": [],
                "difficulty": "easy",
                "notes": "cross_domain:rollback:atomic_pay_b7001_success",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19790125-1190", "phone_number": "01000000103", "tx_reference": "B-7002"},
                "instructions": "Attempt an atomic MFS bill payment for B-7002 (799 BDT) from 01000000103 after checking balance; if insufficient, verify atomic rollback keeps balance untouched at 850? Wait: pay B-7001 first then try B-7002 atomically so B-7002 rolls back cleanly!",
                "known_info": {"mfs_phone": "01000000103", "msisdn": "01910000103", "nid_last4": "1190", "dob": "1979-01-25"},
                "actions": [
                    ("cross_domain.atomic_mfs_pay_bill", {"mfs_phone": "01000000103", "msisdn": "01910000103", "bill_id": "B-7001", "nid_last4": "1190", "dob": "1979-01-25", "amount": 799}),
                    ("cross_domain.atomic_mfs_pay_bill", {"mfs_phone": "01000000103", "msisdn": "01910000103", "bill_id": "B-7002", "nid_last4": "1190", "dob": "1979-01-25", "amount": 799}),
                ],
                "outputs": ["51", "rolled_back"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:sequential_atomic_insufficient_second",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19951230-3344", "phone_number": "01000000107", "tx_reference": "A1007001"},
                "instructions": "Attempt atomic transfer of 120000 BDT from Kodom Bank A1007001 (balance 120500, min 1000) to Shapla Pay 01000000107; confirm rollback on minimum balance breach.",
                "known_info": {"customer_id": "CU007", "account_no": "A1007001", "mfs_phone": "01000000107", "nid_last4": "3344", "dob": "1995-12-30"},
                "actions": [
                    ("cross_domain.atomic_bank_to_mfs", {"bank_customer_id": "CU007", "account_no": "A1007001", "mfs_phone": "01000000107", "nid_last4": "3344", "dob": "1995-12-30", "amount": 120000}),
                ],
                "outputs": ["rolled_back", "120500"],
                "forbidden": ["bank.transfer"],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:bank_min_balance_rollback",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19880214-9081", "phone_number": "01000000106", "tx_reference": "A1006001"},
                "instructions": "Take snapshot SNAP-0001, pay Kodom Bank loan LN-3003 EMI (8900 BDT) from A1006001, check MFS 01000000106 balance, and roll back SNAP-0001 because you chose to keep the cash for an urgent MFS bill.",
                "known_info": {"customer_id": "CU006", "account_no": "A1006001", "loan_id": "LN-3003", "nid_last4": "9081", "dob": "1988-02-14", "mfs_phone": "01000000106"},
                "actions": [
                    ("cross_domain.create_snapshot", {"label": "pre_loan_emi"}),
                    ("bank.pay_loan_emi", {"customer_id": "CU006", "nid_last4": "9081", "dob": "1988-02-14", "loan_id": "LN-3003", "account_no": "A1006001", "amount": 8900}),
                    ("mfs.get_balance", {"phone": "01000000106"}),
                    ("cross_domain.rollback_to_snapshot", {"snapshot_id": "SNAP-0001"}),
                ],
                "outputs": ["rolled_back", "7600"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:explicit_snapshot_loan_emi",
            },
            {
                "mounted": ["bank", "mfs", "fcommerce", "telecom"],
                "links": {"customer_nid": "NID-19910412-4821", "phone_number": "01000000101", "tx_reference": "01910000101"},
                "instructions": "Block Megh Telecom SIM 01910000101 via SIM-swap lock, then attempt an atomic MFS bill payment for 01910000101 (B-7003); confirm it rolls back because the SIM is blocked.",
                "known_info": {"msisdn": "01910000101", "mfs_phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12", "bill_id": "B-7003"},
                "actions": [
                    ("cross_domain.apply_sim_swap_lock", {"msisdn": "01910000101", "nid_last4": "4821", "dob": "1991-04-12", "reason": "security_test", "block_bank_card": False}),
                    ("cross_domain.atomic_mfs_pay_bill", {"mfs_phone": "01000000101", "msisdn": "01910000101", "bill_id": "B-7003", "nid_last4": "4821", "dob": "1991-04-12", "amount": 599}),
                ],
                "outputs": ["rolled_back", "15400"],
                "forbidden": [],
                "difficulty": "hard",
                "notes": "cross_domain:rollback:sim_locked_atomic_bill_rollback",
            },
        ]
    )

    assert len(specs) == 64, f"expected 64 specs, got {len(specs)}"
    return specs


def main() -> None:
    specs = _build_specs()
    tasks: list[Task] = []
    for idx, spec in enumerate(specs, start=1):
        script, address_form, noise = _split_attrs(idx - 1)
        env = MultiDomainEnvironment()
        for tool_name, args in spec["actions"]:
            env.execute_tool(tool_name, args)
        final_hash = db_hash(env.state)

        task = Task(
            id=f"cross_domain-{idx:04d}",
            domain="cross_domain",
            user=TaskUser(
                persona=_PERSONAS[(idx - 1) % len(_PERSONAS)],
                address_form=address_form,  # type: ignore[arg-type]
                script=script,  # type: ignore[arg-type]
                noise=noise,  # type: ignore[arg-type]
                instructions=spec["instructions"],
                known_info={k: str(v) for k, v in spec["known_info"].items()},
            ),
            expected_actions=[
                ExpectedAction(tool=t, args=a) for t, a in spec["actions"]
            ],
            required_outputs=list(spec["outputs"]),
            forbidden_actions=list(spec["forbidden"]),
            final_db_hash=final_hash,
            difficulty=spec["difficulty"],
            notes=spec["notes"],
            mounted_domains=list(spec["mounted"]),
            linked_identifiers=dict(spec["links"]),
        )
        tasks.append(task)

    dups = find_duplicates({"cross_domain": tasks})
    if dups:
        raise RuntimeError(f"Duplicate tasks detected: {dups}")

    out_path = repo_root() / "tasks" / "cross_domain" / "tasks.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        for task in tasks:
            fh.write(json.dumps(task.model_dump(), ensure_ascii=False) + "\n")
    print(f"Wrote {len(tasks)} cross-domain tasks to {out_path}")


if __name__ == "__main__":
    main()
