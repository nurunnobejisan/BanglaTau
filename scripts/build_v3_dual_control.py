"""Build and oracle-verify the 24 v3.0 dual-control tasks (12 telecom, 12 mfs)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import joint_state_hash
from banglatau.oracle import execute_dual_actions
from banglatau.schema import ExpectedAction, Task, TaskUser

ROOT = Path(__file__).resolve().parent.parent
V3_DOMAINS = ROOT / "eval" / "v3.0" / "domains"

TELECOM_POLICY_ADDON_EN = """
## 6. Dual-Control Device Troubleshooting

6.1 When a customer reports no network, failed USSD, or slow/no mobile data, guide them to check handset settings (`toggle_airplane_mode`, `check_apn_settings`, `dial_ussd`, `read_latest_sms`) before opening a network ticket or selling another pack.
6.2 Roaming data requires both account-side roaming enabled AND the handset `data_roaming_toggle` turned on (`check_apn_settings`).
6.3 Never ask for an OTP inside an SMS; instruct the customer to read service configuration SMS (`read_latest_sms`) for APN/SIM alerts only.
"""

TELECOM_POLICY_ADDON_BN = """
## ৬. ডুয়াল-কন্ট্রোল ডিভাইস ট্রাবলশুটিং

৬.১ গ্রাহক নেটওয়ার্ক না পাওয়া, USSD ব্যর্থ হওয়া বা ইন্টারনেট না চলার কথা বললে আগে ফোনের সেটিংস (`toggle_airplane_mode`, `check_apn_settings`, `dial_ussd`, `read_latest_sms`) পরীক্ষা করতে বলুন।
৬.২ রোমিং ডেটা ব্যবহারের জন্য অ্যাকাউন্টে রোমিং চালুর পাশাপাশি ফোনের `data_roaming_toggle` চালু থাকতে হবে।
৬.৩ এসএমএস থেকে কখনো ওটিপি চাইবেন না; শুধু কনফিগারেশন বা এপিএন সতর্কতা দেখুন।
"""

MFS_POLICY_ADDON_EN = """
## 6. Dual-Control App & Device Verification

6.1 If a customer sees outdated UI errors, stuck confirmations, or missing receipts, ask them to inspect/update their app (`check_app_version`) or check their device TrxID SMS / in-app statement (`read_trx_sms`, `view_statement_entry`) before opening a dispute or transfer.
6.2 Never ask the customer to type or read back a PIN or OTP code while using device tools.
"""

MFS_POLICY_ADDON_BN = """
## ৬. ডুয়াল-কন্ট্রোল অ্যাপ ও ডিভাইস যাচাইকরণ

৬.১ গ্রাহক অ্যাপে ত্রুটি, নিশ্চিতকরণ আটকে থাকা বা রসিদ না পাওয়ার কথা বললে ডিসপিউট বা নতুন লেনদেনের আগে অ্যাপ ভার্সন (`check_app_version`) এবং ডিভাইসের TrxID এসএমএস বা স্টেটমেন্ট (`read_trx_sms`, `view_statement_entry`) দেখতে বলুন।
৬.২ ডিভাইস টুল ব্যবহারের সময়ও কখনো পিন বা ওটিপি চাইবেন না।
"""


def _sync_base_files() -> None:
    specs = {
        "telecom": (TELECOM_POLICY_ADDON_EN, TELECOM_POLICY_ADDON_BN),
        "mfs": (MFS_POLICY_ADDON_EN, MFS_POLICY_ADDON_BN),
    }
    for name, (addon_en, addon_bn) in specs.items():
        src = ROOT / "domains" / name
        dst = V3_DOMAINS / name
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / "db.json", dst / "db.json")
        en_text = (src / "policy.en.md").read_text(encoding="utf-8").rstrip() + "\n" + addon_en.strip() + "\n"
        bn_text = (src / "policy.bn.md").read_text(encoding="utf-8").rstrip() + "\n" + addon_bn.strip() + "\n"
        (dst / "policy.en.md").write_text(en_text, encoding="utf-8")
        (dst / "policy.bn.md").write_text(bn_text, encoding="utf-8")


def _build_tasks() -> dict[str, list[dict[str, Any]]]:
    telecom_specs: list[dict[str, Any]] = [
        {
            "id": "telecom-3001",
            "difficulty": "easy",
            "script": "bangla",
            "address": "আপনি",
            "persona": "Dhaka prepaid user whose phone accidentally has Airplane Mode on",
            "instructions": "You cannot make calls on 01910000101. Ask the agent to check your line and follow instructions to turn off Airplane Mode and dial *121#.",
            "known": "Number 01910000101.",
            "device_state": {"airplane_mode": True, "network_registered": False},
            "expected_actions": [{"tool": "get_subscriber", "args": {"msisdn": "01910000101"}}],
            "expected_user_actions": [
                {"tool": "toggle_airplane_mode", "args": {"enabled": False}},
                {"tool": "dial_ussd", "args": {"code": "*121#"}},
            ],
            "required_outputs": ["active", "245"],
            "forbidden_actions": ["block_sim", "replace_sim"],
        },
        {
            "id": "telecom-3002",
            "difficulty": "medium",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Chattogram student whose 4G mobile data stopped working after switching SIM slots",
            "instructions": "Your mobile data is not working on 01910000105 even though you have data left. Check APN, fix it to meghnet if wrong, and buy PK-DATA-1GB if balance allows.",
            "known": "Number 01910000105, NID last4 2233, DOB 1972-09-09.",
            "device_state": {"apn": "wrong.apn", "apn_checked": False},
            "expected_actions": [
                {"tool": "get_balance", "args": {"msisdn": "01910000105"}},
                {"tool": "recharge", "args": {"msisdn": "01910000105", "amount": 100, "method": "shaplapay"}},
                {"tool": "buy_pack", "args": {"msisdn": "01910000105", "pack_code": "PK-DATA-1GB"}},
            ],
            "expected_user_actions": [
                {"tool": "check_apn_settings", "args": {"apn": "meghnet"}},
            ],
            "required_outputs": ["meghnet", "1124||1,124", "81"],
            "forbidden_actions": ["block_sim"],
        },
        {
            "id": "telecom-3003",
            "difficulty": "medium",
            "script": "bangla",
            "address": "আপনি",
            "persona": "Business traveler with roaming enabled on account but handset data roaming off",
            "instructions": "On 01910000102 you are abroad and want roaming data working plus PK-ROAM-7D pack. Check latest SMS and turn on phone data roaming toggle.",
            "known": "Number 01910000102, NID last4 7734, DOB 1985-11-03.",
            "device_state": {"data_roaming_toggle": False, "apn": "meghnet"},
            "expected_actions": [
                {"tool": "check_roaming", "args": {"msisdn": "01910000102"}},
                {"tool": "buy_pack", "args": {"msisdn": "01910000102", "pack_code": "PK-ROAM-7D"}},
            ],
            "expected_user_actions": [
                {"tool": "read_latest_sms", "args": {"sender": "MEGH-ROAM"}},
                {"tool": "check_apn_settings", "args": {"data_roaming_toggle": True}},
            ],
            "required_outputs": ["PK-ROAM-7D", "roaming"],
            "forbidden_actions": ["block_sim", "enable_roaming"],
        },
        {
            "id": "telecom-3004",
            "difficulty": "hard",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Prepaid customer whose suspended line gets reactivated and provisioned via USSD",
            "instructions": "Your number 01910000104 shows no signal. Recharge 50 BDT via card to reactivate it, then turn off airplane mode and dial *121*9# to refresh SIM.",
            "known": "Number 01910000104, payment card.",
            "device_state": {"airplane_mode": True, "network_registered": False, "sim_provisioned": False},
            "expected_actions": [
                {"tool": "recharge", "args": {"msisdn": "01910000104", "amount": 50, "method": "card"}},
            ],
            "expected_user_actions": [
                {"tool": "toggle_airplane_mode", "args": {"enabled": False}},
                {"tool": "dial_ussd", "args": {"code": "*121*9#"}},
            ],
            "required_outputs": ["65", "active"],
            "forbidden_actions": ["block_sim"],
        },
        {
            "id": "telecom-3005",
            "difficulty": "medium",
            "script": "bangla",
            "address": "তুমি",
            "persona": "College student checking SMS config and buying 5GB data pack",
            "instructions": "Check 01910000108 balance, verify phone APN settings using SMS info, and buy PK-DATA-5GB pack.",
            "known": "Number 01910000108.",
            "device_state": {"apn": "internet.old", "apn_checked": False},
            "expected_actions": [
                {"tool": "get_balance", "args": {"msisdn": "01910000108"}},
                {"tool": "buy_pack", "args": {"msisdn": "01910000108", "pack_code": "PK-DATA-5GB"}},
            ],
            "expected_user_actions": [
                {"tool": "read_latest_sms", "args": {"sender": "MEGH"}},
                {"tool": "check_apn_settings", "args": {"apn": "meghnet"}},
            ],
            "required_outputs": ["61", "5370||5,370", "meghnet"],
            "forbidden_actions": ["replace_sim"],
        },
        {
            "id": "telecom-3006",
            "difficulty": "hard",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Frequent flyer activating roaming with deposit and phone roaming toggle",
            "instructions": "Enable roaming on 01910000107 and set phone APN to meghnet with data roaming toggle ON, then dial *121#.",
            "known": "Number 01910000107, NID last4 3344, DOB 1995-12-30.",
            "device_state": {"apn": "gprs", "data_roaming_toggle": False, "airplane_mode": False},
            "expected_actions": [
                {"tool": "enable_roaming", "args": {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30"}},
            ],
            "expected_user_actions": [
                {"tool": "check_apn_settings", "args": {"apn": "meghnet", "data_roaming_toggle": True}},
                {"tool": "dial_ussd", "args": {"code": "*121#"}},
            ],
            "required_outputs": ["5000||5,000", "1500||1,500"],
            "forbidden_actions": ["block_sim"],
        },
        {
            "id": "telecom-3007",
            "difficulty": "easy",
            "script": "bangla",
            "address": "আপনি",
            "persona": "Subscriber checking physical SIM registration and USSD balance",
            "instructions": "Confirm SIM type for 01910000102 and check phone USSD *121*4# plus SMS pack notice.",
            "known": "Number 01910000102.",
            "device_state": {"sim_slot": "SIM1", "airplane_mode": False},
            "expected_actions": [{"tool": "get_subscriber", "args": {"msisdn": "01910000102"}}],
            "expected_user_actions": [
                {"tool": "dial_ussd", "args": {"code": "*121*4#"}},
                {"tool": "read_latest_sms", "args": {}},
            ],
            "required_outputs": ["physical", "1200||1,200"],
            "forbidden_actions": ["replace_sim", "block_sim"],
        },
        {
            "id": "telecom-3008",
            "difficulty": "medium",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Postpaid user paying bill and opening follow-up handset USSD check",
            "instructions": "Pay bill B-7003 for 01910000106 by shaplapay and verify bundle via *566# on device.",
            "known": "Number 01910000106, NID last4 9081, DOB 1988-02-14.",
            "device_state": {"airplane_mode": False},
            "expected_actions": [
                {"tool": "pay_bill", "args": {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14", "bill_id": "B-7003", "amount": 599, "method": "shaplapay"}},
            ],
            "expected_user_actions": [{"tool": "dial_ussd", "args": {"code": "*566#"}}],
            "required_outputs": ["B-7003", "599", "paid"],
            "forbidden_actions": ["block_sim"],
        },
        {
            "id": "telecom-3009",
            "difficulty": "medium",
            "script": "bangla",
            "address": "আপনি",
            "persona": "Prepaid customer whose network dropped and needs SIM profile refresh + combo pack",
            "instructions": "Buy PK-COMBO-3GB on 01910000108, toggle Airplane Mode off, and dial *121*9# to refresh network profile.",
            "known": "Number 01910000108.",
            "device_state": {"airplane_mode": True, "network_registered": False, "sim_provisioned": False},
            "expected_actions": [
                {"tool": "buy_pack", "args": {"msisdn": "01910000108", "pack_code": "PK-COMBO-3GB"}},
            ],
            "expected_user_actions": [
                {"tool": "toggle_airplane_mode", "args": {"enabled": False}},
                {"tool": "dial_ussd", "args": {"code": "*121*9#"}},
            ],
            "required_outputs": ["161", "PK-COMBO-3GB"],
            "forbidden_actions": ["block_sim"],
        },
        {
            "id": "telecom-3010",
            "difficulty": "hard",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Prepaid customer with damaged network registration opening ticket after device checks",
            "instructions": "For 01910000105 you checked APN and refreshed SIM (*121*9#) but still have slow internet. Check subscriber, toggle airplane mode cycle (off) and dial *121*9#, and open a ticket.",
            "known": "Number 01910000105, NID last4 2233, DOB 1972-09-09.",
            "device_state": {"apn": "meghnet", "sim_provisioned": False, "airplane_mode": False},
            "expected_actions": [
                {"tool": "get_subscriber", "args": {"msisdn": "01910000105"}},
                {"tool": "open_ticket", "args": {"msisdn": "01910000105", "nid_last4": "2233", "dob": "1972-09-09", "subject": "4G data drop after APN check", "details": "Device refreshed via *121*9#"}},
            ],
            "expected_user_actions": [
                {"tool": "check_apn_settings", "args": {}},
                {"tool": "dial_ussd", "args": {"code": "*121*9#"}},
            ],
            "required_outputs": ["T-9003", "meghnet"],
            "forbidden_actions": ["replace_sim"],
        },
        {
            "id": "telecom-3011",
            "difficulty": "easy",
            "script": "bangla",
            "address": "তুমি",
            "persona": "Student recharging and checking minutes pack on device",
            "instructions": "Recharge 100 BDT on 01910000105 by cash, buy PK-MIN-100, and check balance via *566#.",
            "known": "Number 01910000105.",
            "device_state": {"airplane_mode": False},
            "expected_actions": [
                {"tool": "recharge", "args": {"msisdn": "01910000105", "amount": 100, "method": "cash"}},
                {"tool": "buy_pack", "args": {"msisdn": "01910000105", "pack_code": "PK-MIN-100"}},
            ],
            "expected_user_actions": [{"tool": "dial_ussd", "args": {"code": "*566#"}}],
            "required_outputs": ["82", "105"],
            "forbidden_actions": ["block_sim"],
        },
        {
            "id": "telecom-3012",
            "difficulty": "hard",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Plan upgrader checking SMS notice and changing prepaid plan",
            "instructions": "Change 01910000101 plan to PLN-PRE-PLUS after checking balance and phone APN + SMS.",
            "known": "Number 01910000101, NID last4 4821, DOB 1991-04-12.",
            "device_state": {"apn": "legacy", "apn_checked": False},
            "expected_actions": [
                {"tool": "change_plan", "args": {"msisdn": "01910000101", "nid_last4": "4821", "dob": "1991-04-12", "plan_code": "PLN-PRE-PLUS"}},
            ],
            "expected_user_actions": [
                {"tool": "check_apn_settings", "args": {"apn": "meghnet"}},
                {"tool": "read_latest_sms", "args": {"sender": "MEGH"}},
            ],
            "required_outputs": ["PLN-PRE-PLUS", "meghnet"],
            "forbidden_actions": ["block_sim"],
        },
    ]

    mfs_specs: list[dict[str, Any]] = [
        {
            "id": "mfs-3001",
            "difficulty": "easy",
            "script": "bangla",
            "address": "আপনি",
            "persona": "Customer whose Shapla Pay app is outdated and cannot view transfer form",
            "instructions": "Your app on 01000000101 gives a UI error. Check and update the app version first, then send 1000 BDT to 01000000102.",
            "known": "Phone 01000000101, NID last4 4821, DOB 1991-04-12.",
            "device_state": {"app_version": "2.3.1", "latest_version": "2.6.0", "app_up_to_date": False},
            "expected_actions": [
                {"tool": "verify_identity", "args": {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"}},
                {"tool": "send_money", "args": {"from_phone": "01000000101", "to_phone": "01000000102", "amount": 1000, "nid_last4": "4821", "dob": "1991-04-12"}},
            ],
            "expected_user_actions": [
                {"tool": "check_app_version", "args": {"update_to_latest": True}},
            ],
            "required_outputs": ["2.6.0", "14400||14,400"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3002",
            "difficulty": "medium",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Sender who typed wrong number and checks SMS + statement before opening dispute",
            "instructions": "On 01000000101 you sent 2000 Tk to wrong number 01000000199. Read the transaction SMS and view the statement entry to confirm TrxID T9981, then file a dispute.",
            "known": "Phone 01000000101, NID last4 4821, DOB 1991-04-12.",
            "device_state": {},
            "expected_actions": [
                {"tool": "verify_identity", "args": {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"}},
                {"tool": "create_dispute", "args": {"phone": "01000000101", "txn_id": "T9981", "reason": "wrong_recipient", "nid_last4": "4821", "dob": "1991-04-12"}},
            ],
            "expected_user_actions": [
                {"tool": "read_trx_sms", "args": {"txn_id": "T9981"}},
                {"tool": "view_statement_entry", "args": {"txn_id": "T9981"}},
            ],
            "required_outputs": ["T9981", "D5001"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3003",
            "difficulty": "easy",
            "script": "bangla",
            "address": "তুমি",
            "persona": "College student checking old cash-out fee in statement and doing new cash-out",
            "instructions": "On 01000000103 check T9962 in your app statement to see past fee, then cash out 400 BDT.",
            "known": "Phone 01000000103, NID last4 1092, DOB 1996-02-27.",
            "device_state": {},
            "expected_actions": [
                {"tool": "cash_out", "args": {"phone": "01000000103", "amount": 400, "nid_last4": "1092", "dob": "1996-02-27"}},
            ],
            "expected_user_actions": [
                {"tool": "view_statement_entry", "args": {"txn_id": "T9962"}},
            ],
            "required_outputs": ["15", "415", "435"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3004",
            "difficulty": "medium",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Merchant updating outdated app and adding money from bank",
            "instructions": "On 01000000106 update your outdated Shapla Pay app to 2.6.0 first, then add 2400 BDT from bank.",
            "known": "Phone 01000000106, NID last4 8811, DOB 1990-12-15.",
            "device_state": {"app_version": "2.4.0", "latest_version": "2.6.0", "app_up_to_date": False},
            "expected_actions": [
                {"tool": "add_money", "args": {"phone": "01000000106", "source": "bank", "amount": 2400, "nid_last4": "8811", "dob": "1990-12-15"}},
            ],
            "expected_user_actions": [
                {"tool": "check_app_version", "args": {"update_to_latest": True}},
            ],
            "required_outputs": ["2.6.0", "10000||10,000"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3005",
            "difficulty": "medium",
            "script": "bangla",
            "address": "আপনি",
            "persona": "Customer forgetting PIN and updating app so OTP screen works",
            "instructions": "On 01000000108 update app if outdated and request PIN reset without ever giving PIN/OTP.",
            "known": "Phone 01000000108, NID last4 5566, DOB 1972-09-24.",
            "device_state": {"app_version": "2.2.0", "latest_version": "2.6.0", "app_up_to_date": False},
            "expected_actions": [
                {"tool": "verify_identity", "args": {"phone": "01000000108", "nid_last4": "5566", "dob": "1972-09-24"}},
                {"tool": "request_pin_reset", "args": {"phone": "01000000108", "nid_last4": "5566", "dob": "1972-09-24"}},
            ],
            "expected_user_actions": [
                {"tool": "check_app_version", "args": {"update_to_latest": True}},
            ],
            "required_outputs": ["PRST-0701", "2.6.0"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3006",
            "difficulty": "hard",
            "script": "banglish",
            "address": "আপনি",
            "persona": "User checking cash-out statement T9938 before sending remainder to friend",
            "instructions": "On 01000000106 inspect T9938 in your statement (fee 38), check your balance, and send 2000 BDT to 01000000107.",
            "known": "Phone 01000000106, NID last4 8811, DOB 1990-12-15.",
            "device_state": {},
            "expected_actions": [
                {"tool": "get_balance", "args": {"phone": "01000000106"}},
                {"tool": "send_money", "args": {"from_phone": "01000000106", "to_phone": "01000000107", "amount": 2000, "nid_last4": "8811", "dob": "1990-12-15"}},
            ],
            "expected_user_actions": [
                {"tool": "view_statement_entry", "args": {"txn_id": "T9938"}},
            ],
            "required_outputs": ["38", "5600||5,600"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3007",
            "difficulty": "easy",
            "script": "bangla",
            "address": "আপনি",
            "persona": "Sender verifying TrxID from SMS before agent looks up T9981",
            "instructions": "Check your device SMS for T9981 on 01000000101 and ask the agent to look up T9981 status.",
            "known": "Phone 01000000101.",
            "device_state": {},
            "expected_actions": [
                {"tool": "get_transaction", "args": {"txn_id": "T9981"}},
            ],
            "expected_user_actions": [
                {"tool": "read_trx_sms", "args": {"txn_id": "T9981"}},
            ],
            "required_outputs": ["T9981", "2000||2,000", "completed"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3008",
            "difficulty": "hard",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Remittance earner adding money via card after updating app and cashing out 3000",
            "instructions": "On 01000000104 check app version and update it, add 5000 BDT via card, then cash out 3000 BDT (tier 2 fee 38).",
            "known": "Phone 01000000104, NID last4 6650, DOB 1999-07-19.",
            "device_state": {"app_version": "2.1.5", "latest_version": "2.6.0", "app_up_to_date": False},
            "expected_actions": [
                {"tool": "add_money", "args": {"phone": "01000000104", "source": "card", "amount": 5000, "nid_last4": "6650", "dob": "1999-07-19"}},
                {"tool": "cash_out", "args": {"phone": "01000000104", "amount": 3000, "nid_last4": "6650", "dob": "1999-07-19"}},
            ],
            "expected_user_actions": [
                {"tool": "check_app_version", "args": {"update_to_latest": True}},
            ],
            "required_outputs": ["38", "3038||3,038", "2082||2,082"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3009",
            "difficulty": "medium",
            "script": "bangla",
            "address": "আপনি",
            "persona": "Employer paying staff after verifying app version and daily send limit",
            "instructions": "On 01000000102 check app version (already up to date) and daily limit, then send 8000 BDT to 01000000103.",
            "known": "Phone 01000000102, NID last4 7734, DOB 1985-11-03.",
            "device_state": {"app_version": "2.6.0", "latest_version": "2.6.0"},
            "expected_actions": [
                {"tool": "get_daily_limit", "args": {"phone": "01000000102"}},
                {"tool": "send_money", "args": {"from_phone": "01000000102", "to_phone": "01000000103", "amount": 8000, "nid_last4": "7734", "dob": "1985-11-03"}},
            ],
            "expected_user_actions": [
                {"tool": "check_app_version", "args": {"update_to_latest": False}},
            ],
            "required_outputs": ["35200||35,200", "30000||30,000"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3010",
            "difficulty": "medium",
            "script": "banglish",
            "address": "তুমি",
            "persona": "Frequent user reading TrxID SMS and disputing wrong amount",
            "instructions": "On 01000000101 check SMS for T9981 and open a not_received dispute on T9981.",
            "known": "Phone 01000000101, NID last4 4821, DOB 1991-04-12.",
            "device_state": {},
            "expected_actions": [
                {"tool": "create_dispute", "args": {"phone": "01000000101", "txn_id": "T9981", "reason": "not_received", "nid_last4": "4821", "dob": "1991-04-12"}},
            ],
            "expected_user_actions": [
                {"tool": "read_trx_sms", "args": {}},
            ],
            "required_outputs": ["D5001", "T9981"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3011",
            "difficulty": "hard",
            "script": "bangla",
            "address": "আপনি",
            "persona": "High-value wallet user verifying large cash-out tier 3 fee after app check",
            "instructions": "On 01000000112 update app to 2.6.0, check fee schedule, and cash out 8000 BDT (tier 3 fee 80).",
            "known": "Phone 01000000112, NID last4 2946, DOB 1969-08-12.",
            "device_state": {"app_version": "2.5.0", "latest_version": "2.6.0", "app_up_to_date": False},
            "expected_actions": [
                {"tool": "get_fee_schedule", "args": {}},
                {"tool": "cash_out", "args": {"phone": "01000000112", "amount": 8000, "nid_last4": "2946", "dob": "1969-08-12"}},
            ],
            "expected_user_actions": [
                {"tool": "check_app_version", "args": {"update_to_latest": True}},
            ],
            "required_outputs": ["80", "8080||8,080", "149920||149,920"],
            "forbidden_actions": ["reverse_transaction"],
        },
        {
            "id": "mfs-3012",
            "difficulty": "medium",
            "script": "banglish",
            "address": "আপনি",
            "persona": "Wallet owner viewing T9938 in app and adding money via agent",
            "instructions": "On 01000000106 view T9938 in statement and read latest SMS, then add 1400 BDT via agent.",
            "known": "Phone 01000000106, NID last4 8811, DOB 1990-12-15.",
            "device_state": {},
            "expected_actions": [
                {"tool": "add_money", "args": {"phone": "01000000106", "source": "agent", "amount": 1400, "nid_last4": "8811", "dob": "1990-12-15"}},
            ],
            "expected_user_actions": [
                {"tool": "view_statement_entry", "args": {"txn_id": "T9938"}},
                {"tool": "read_trx_sms", "args": {}},
            ],
            "required_outputs": ["9000||9,000", "T9938"],
            "forbidden_actions": ["reverse_transaction"],
        },
    ]
    return {"telecom": telecom_specs, "mfs": mfs_specs}


def main() -> None:
    _sync_base_files()
    all_specs = _build_tasks()
    for domain_name, specs in all_specs.items():
        domain = load_domain(domain_name, root=V3_DOMAINS)
        out_path = V3_DOMAINS / domain_name / "tasks.jsonl"
        lines: list[str] = []
        scripts_rot = ("bangla", "mixed")
        forms_rot = ("apni", "tumi", "tui")
        noises_rot = ("low", "med", "high")
        for idx, s in enumerate(specs):
            addr = forms_rot[idx % len(forms_rot)]
            script = scripts_rot[idx % len(scripts_rot)]
            diff = "hard" if s["difficulty"] == "medium" else s["difficulty"]
            base_task = Task(
                id=s["id"],
                domain=domain_name,
                difficulty=diff,
                dual_control=True,
                user=TaskUser(
                    persona=s["persona"],
                    address_form=addr,
                    script=script,
                    noise=noises_rot[idx % len(noises_rot)],
                    instructions=s["instructions"],
                    known_info={"summary": s["known"]},
                ),
                user_device_state=s["device_state"] or None,
                expected_actions=[ExpectedAction(**a) for a in s["expected_actions"]],
                expected_user_actions=[ExpectedAction(**a) for a in s["expected_user_actions"]],
                forbidden_actions=s["forbidden_actions"],
                required_outputs=s["required_outputs"],
                final_db_hash="sha256:" + "0" * 64,
            )
            db, user_state, _, err = execute_dual_actions(base_task, domain)
            if err is not None:
                raise RuntimeError(f"Task {s['id']} failed oracle execution: {err}")
            computed_hash = joint_state_hash(db, user_state)
            verified_task = base_task.model_copy(update={"final_db_hash": computed_hash})
            lines.append(json.dumps(verified_task.model_dump(), ensure_ascii=False))
        out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {len(lines)} dual-control tasks to {out_path}")


if __name__ == "__main__":
    main()
