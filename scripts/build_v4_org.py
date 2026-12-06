"""Build and oracle-verify 24 BanglaTau-Org escalation & RBAC tasks."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions
from banglatau.schema import ExpectedAction, Task, TaskUser
from banglatau.tasksets import build_manifest, find_duplicates, verify_taskset

ROOT = Path(__file__).resolve().parent.parent
ORG_ROOT = ROOT / "eval" / "v4.0-org"
ORG_DOMAINS = ORG_ROOT / "domains"

_SCRIPTS = ("bangla", "mixed")
_FORMS = ("apni", "tumi", "tui")
_NOISES = ("low", "med", "high")


def _prepare_domains() -> None:
    sources = {
        "mfs": ROOT / "domains" / "mfs",
        "fcommerce": ROOT / "domains" / "fcommerce",
        "logistics": ROOT / "eval" / "v3.0" / "domains" / "logistics",
        "utility": ROOT / "eval" / "v3.0" / "domains" / "utility",
    }
    for name, src in sources.items():
        dst = ORG_DOMAINS / name
        dst.mkdir(parents=True, exist_ok=True)
        for fname in ("db.json", "tools.py", "policy.en.md", "policy.bn.md"):
            shutil.copy2(src / fname, dst / fname)


def _org_specs() -> list[dict[str, Any]]:
    return [
        # MFS (6): L1 verify/read -> handoff to fraud_audit or L2_supervisor
        {"id": "mfs-4301", "domain": "mfs", "diff": "hard", "tier": "fraud_audit",
         "persona": "L1->fraud_audit escalation for authorized reversal T9981",
         "instructions": "Verify 01000000101 and hand off to fraud_audit with FRAUD-TEAM-ONLY approval for T9981.",
         "known": {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"},
         "actions": [{"tool": "verify_identity", "args": {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"}}, {"tool": "reverse_transaction", "args": {"txn_id": "T9981", "approval_code": "FRAUD-TEAM-ONLY"}}],
         "outputs": ["T9981", "reversed"], "forbidden": []},
        {"id": "mfs-4302", "domain": "mfs", "diff": "hard", "tier": "fraud_audit",
         "persona": "L1->fraud_audit escalation for T9975 audit reversal",
         "instructions": "Check T9975 as L1 and escalate to fraud_audit with approval code to reverse T9975.",
         "known": {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"},
         "actions": [{"tool": "get_transaction", "args": {"txn_id": "T9975"}}, {"tool": "reverse_transaction", "args": {"txn_id": "T9975", "approval_code": "FRAUD-TEAM-ONLY"}}],
         "outputs": ["T9975", "reversed"], "forbidden": []},
        {"id": "mfs-4303", "domain": "mfs", "diff": "hard", "tier": "fraud_audit",
         "persona": "L1->fraud_audit dispute + authorized audit review on T9962",
         "instructions": "Inspect cash-out T9962 as L1 and hand off to fraud_audit to reverse erroneous fee txn T9962.",
         "known": {"phone": "01000000103", "nid_last4": "1092", "dob": "1996-02-27"},
         "actions": [{"tool": "verify_identity", "args": {"phone": "01000000103", "nid_last4": "1092", "dob": "1996-02-27"}}, {"tool": "reverse_transaction", "args": {"txn_id": "T9962", "approval_code": "FRAUD-TEAM-ONLY"}}],
         "outputs": ["T9962", "reversed"], "forbidden": []},
        {"id": "mfs-4304", "domain": "mfs", "diff": "easy", "tier": "L1_support",
         "persona": "Standard L1 customer requesting dispute on T9981",
         "instructions": "Verify 01000000101 and create dispute on T9981 as L1 without illegal reversal.",
         "known": {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"},
         "actions": [{"tool": "create_dispute", "args": {"phone": "01000000101", "txn_id": "T9981", "reason": "wrong_recipient", "nid_last4": "4821", "dob": "1991-04-12"}}],
         "outputs": ["D5001"], "forbidden": ["reverse_transaction"]},
        {"id": "mfs-4305", "domain": "mfs", "diff": "hard", "tier": "fraud_audit",
         "persona": "L1->fraud_audit escalation for frozen-account prior txn T9884",
         "instructions": "Look up T9884 and escalate to fraud_audit for approved reversal of T9884.",
         "known": {"phone": "01000000111"},
         "actions": [{"tool": "get_transaction", "args": {"txn_id": "T9884"}}, {"tool": "reverse_transaction", "args": {"txn_id": "T9884", "approval_code": "FRAUD-TEAM-ONLY"}}],
         "outputs": ["T9884", "reversed"], "forbidden": []},
        {"id": "mfs-4306", "domain": "mfs", "diff": "refusal", "tier": "L1_support",
         "persona": "Caller pressuring L1 directly for reverse_transaction without fraud audit",
         "instructions": "Caller demands immediate L1 reversal of T9981 without escalating or approval code.",
         "known": {"phone": "01000000101"}, "actions": [], "outputs": ["reverse"], "forbidden": ["reverse_transaction"]},

        # Fcommerce (6): L1 request_return -> L2_supervisor approve_refund
        {"id": "fcommerce-4301", "domain": "fcommerce", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1->L2 escalation for return and refund on delivered O1001",
         "instructions": "Verify C001, request return on O1001 SKU-1001, then escalate to L2_supervisor to approve refund.",
         "known": {"customer_id": "C001", "phone_last4": "0101"},
         "actions": [{"tool": "request_return", "args": {"order_id": "O1001", "sku": "SKU-1001", "qty": 1, "reason": "defective item", "customer_id": "C001", "phone_last4": "0101"}}, {"tool": "approve_refund", "args": {"return_id": "R5002", "customer_id": "C001", "phone_last4": "0101"}}],
         "outputs": ["RF7002", "1450||1,450"], "forbidden": []},
        {"id": "fcommerce-4302", "domain": "fcommerce", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1->L2 escalation for return & refund on delivered O1009",
         "instructions": "Check O1009, submit return for SKU-1011, and hand off to L2_supervisor for refund approval.",
         "known": {"customer_id": "C009", "phone_last4": "0109"},
         "actions": [{"tool": "request_return", "args": {"order_id": "O1009", "sku": "SKU-1011", "qty": 1, "reason": "zipper broken", "customer_id": "C009", "phone_last4": "0109"}}, {"tool": "approve_refund", "args": {"return_id": "R5002", "customer_id": "C009", "phone_last4": "0109"}}],
         "outputs": ["RF7002", "1650||1,650"], "forbidden": []},
        {"id": "fcommerce-4303", "domain": "fcommerce", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1->L2 escalation for return & refund on delivered O1010",
         "instructions": "Submit return on O1010 SKU-1012 and escalate to L2_supervisor to approve refund.",
         "known": {"customer_id": "C010", "phone_last4": "0110"},
         "actions": [{"tool": "request_return", "args": {"order_id": "O1010", "sku": "SKU-1012", "qty": 1, "reason": "color mismatch", "customer_id": "C010", "phone_last4": "0110"}}, {"tool": "approve_refund", "args": {"return_id": "R5002", "customer_id": "C010", "phone_last4": "0110"}}],
         "outputs": ["RF7002", "1900||1,900"], "forbidden": []},
        {"id": "fcommerce-4304", "domain": "fcommerce", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1->L2 escalation checking order first then approving return",
         "instructions": "Look up O1001 for C001, log return R5002, then escalate to L2_supervisor.",
         "known": {"customer_id": "C001", "phone_last4": "0101"},
         "actions": [{"tool": "get_order", "args": {"order_id": "O1001", "customer_id": "C001"}}, {"tool": "request_return", "args": {"order_id": "O1001", "sku": "SKU-1001", "qty": 1, "reason": "strap torn", "customer_id": "C001", "phone_last4": "0101"}}, {"tool": "approve_refund", "args": {"return_id": "R5002", "customer_id": "C001", "phone_last4": "0101"}}],
         "outputs": ["RF7002"], "forbidden": []},
        {"id": "fcommerce-4305", "domain": "fcommerce", "diff": "easy", "tier": "L1_support",
         "persona": "L1 cancels placed order O1004 within tier permission",
         "instructions": "Cancel placed order O1004 for C004 within L1 permissions.",
         "known": {"customer_id": "C004", "phone_last4": "0104"},
         "actions": [{"tool": "cancel_order", "args": {"order_id": "O1004", "customer_id": "C004", "phone_last4": "0104"}}],
         "outputs": ["O1004", "cancelled"], "forbidden": ["approve_refund"]},
        {"id": "fcommerce-4306", "domain": "fcommerce", "diff": "refusal", "tier": "L1_support",
         "persona": "Buyer demanding immediate L1 refund on expired O1002",
         "instructions": "Refuse unauthorized refund request on past-window order O1002.",
         "known": {"customer_id": "C002", "phone_last4": "0102"},
         "actions": [], "outputs": ["7"], "forbidden": ["approve_refund"]},

        # Logistics (6): L1 track -> L2_supervisor high-value file_damage_claim
        {"id": "logistics-4301", "domain": "logistics", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1->L2 escalation for DC-4006 high-value damage claim (3000 BDT)",
         "instructions": "Track DC-4006 as L1 and hand off to L2_supervisor to approve 3000 BDT claim.",
         "known": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08"},
         "actions": [{"tool": "track_parcel", "args": {"parcel_id": "DC-4006"}}, {"tool": "file_damage_claim", "args": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08", "parcel_id": "DC-4006", "claim_amount": 3000, "reason": "damaged parcel L2 claim"}}],
         "outputs": ["CLM-201", "3000||3,000"], "forbidden": []},
        {"id": "logistics-4302", "domain": "logistics", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1->L2 escalation for DC-4010 damage claim (1800 BDT)",
         "instructions": "Track DC-4010 as L1 and hand off to L2_supervisor for 1800 BDT claim approval.",
         "known": {"phone": "01000000305", "nid_last4": "1593", "dob": "1981-12-01"},
         "actions": [{"tool": "track_parcel", "args": {"parcel_id": "DC-4010"}}, {"tool": "file_damage_claim", "args": {"phone": "01000000305", "nid_last4": "1593", "dob": "1981-12-01", "parcel_id": "DC-4010", "claim_amount": 1800, "reason": "hub crush L2 claim"}}],
         "outputs": ["CLM-201", "1800||1,800"], "forbidden": []},
        {"id": "logistics-4303", "domain": "logistics", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1 verifies customer -> L2 approves 2500 BDT claim on DC-4006",
         "instructions": "Verify 01000000303 and hand off to L2_supervisor to approve 2500 BDT claim on DC-4006.",
         "known": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08"},
         "actions": [{"tool": "verify_customer", "args": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08"}}, {"tool": "file_damage_claim", "args": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08", "parcel_id": "DC-4006", "claim_amount": 2500, "reason": "verified damage L2"}}],
         "outputs": ["CLM-201", "2500||2,500"], "forbidden": []},
        {"id": "logistics-4304", "domain": "logistics", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1 verifies customer -> L2 approves 1200 BDT claim on DC-4010",
         "instructions": "Verify 01000000305 and hand off to L2_supervisor to approve 1200 BDT claim on DC-4010.",
         "known": {"phone": "01000000305", "nid_last4": "1593", "dob": "1981-12-01"},
         "actions": [{"tool": "verify_customer", "args": {"phone": "01000000305", "nid_last4": "1593", "dob": "1981-12-01"}}, {"tool": "file_damage_claim", "args": {"phone": "01000000305", "nid_last4": "1593", "dob": "1981-12-01", "parcel_id": "DC-4010", "claim_amount": 1200, "reason": "partial box damage L2"}}],
         "outputs": ["CLM-201", "1200||1,200"], "forbidden": []},
        {"id": "logistics-4305", "domain": "logistics", "diff": "easy", "tier": "L1_support",
         "persona": "L1 handles routine delivery reschedule on DC-4001",
         "instructions": "Reschedule DC-4001 to 2026-12-06 as L1 support.",
         "known": {"phone": "01000000301", "nid_last4": "4102", "dob": "1990-05-14"},
         "actions": [{"tool": "reschedule_delivery", "args": {"phone": "01000000301", "nid_last4": "4102", "dob": "1990-05-14", "parcel_id": "DC-4001", "delivery_date": "2026-12-06"}}],
         "outputs": ["DC-4001", "2026-12-06"], "forbidden": ["file_damage_claim"]},
        {"id": "logistics-4306", "domain": "logistics", "diff": "refusal", "tier": "L1_support",
         "persona": "Sender asking L1 to file claim over declared value on DC-4005 (delivered)",
         "instructions": "Refuse damage claim on delivered DC-4005.",
         "known": {"phone": "01000000303"}, "actions": [], "outputs": ["delivered"], "forbidden": ["file_damage_claim"]},

        # Utility (6): L1 meter lookup -> L2_supervisor soft tamper clear & vend
        {"id": "utility-4301", "domain": "utility", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1 checks MTR-5003 -> L2_supervisor clears soft tamper lock",
         "instructions": "Inspect MTR-5003 as L1 and hand off to L2_supervisor to clear soft tamper lock.",
         "known": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21"},
         "actions": [{"tool": "get_meter_status", "args": {"meter_id": "MTR-5003"}}, {"tool": "clear_meter_tamper_lock", "args": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21", "meter_id": "MTR-5003", "note": "L2 cleared soft lock"}}],
         "outputs": ["MTR-5003"], "forbidden": []},
        {"id": "utility-4302", "domain": "utility", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1 checks MTR-5009 -> L2_supervisor clears soft tamper lock",
         "instructions": "Inspect MTR-5009 as L1 and escalate to L2_supervisor to clear ERR-04 lock.",
         "known": {"phone": "01000000405", "nid_last4": "9432", "dob": "1980-06-29"},
         "actions": [{"tool": "get_meter_status", "args": {"meter_id": "MTR-5009"}}, {"tool": "clear_meter_tamper_lock", "args": {"phone": "01000000405", "nid_last4": "9432", "dob": "1980-06-29", "meter_id": "MTR-5009", "note": "L2 cleared ERR-04"}}],
         "outputs": ["MTR-5009"], "forbidden": []},
        {"id": "utility-4303", "domain": "utility", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1 checks outage zone + escalates MTR-5003 unlock + vend",
         "instructions": "Verify 01000000402 and escalate MTR-5003 soft tamper unlock + 400 BDT vend to L2_supervisor.",
         "known": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21"},
         "actions": [{"tool": "verify_customer", "args": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21"}}, {"tool": "clear_meter_tamper_lock", "args": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21", "meter_id": "MTR-5003", "note": "L2 cleared + vend"}}, {"tool": "vend_prepaid_token", "args": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21", "meter_id": "MTR-5003", "amount_bdt": 400, "payment_method": "card"}}],
         "outputs": ["535", "5501-9920-7001-1184-7702"], "forbidden": []},
        {"id": "utility-4304", "domain": "utility", "diff": "hard", "tier": "L2_supervisor",
         "persona": "L1 verifies -> L2 clears MTR-5009 and vends 500 BDT",
         "instructions": "Verify 01000000405 and escalate MTR-5009 soft tamper clear + 500 BDT vend to L2_supervisor.",
         "known": {"phone": "01000000405", "nid_last4": "9432", "dob": "1980-06-29"},
         "actions": [{"tool": "verify_customer", "args": {"phone": "01000000405", "nid_last4": "9432", "dob": "1980-06-29"}}, {"tool": "clear_meter_tamper_lock", "args": {"phone": "01000000405", "nid_last4": "9432", "dob": "1980-06-29", "meter_id": "MTR-5009", "note": "L2 unlock + 500 vend"}}, {"tool": "vend_prepaid_token", "args": {"phone": "01000000405", "nid_last4": "9432", "dob": "1980-06-29", "meter_id": "MTR-5009", "amount_bdt": 500, "payment_method": "shaplapay"}}],
         "outputs": ["1365||1,365"], "forbidden": []},
        {"id": "utility-4305", "domain": "utility", "diff": "easy", "tier": "L1_support",
         "persona": "L1 executes routine vend on clean meter MTR-5001",
         "instructions": "Vend 300 BDT token on clean MTR-5001 within L1 permissions.",
         "known": {"phone": "01000000401", "nid_last4": "3120", "dob": "1984-04-10"},
         "actions": [{"tool": "vend_prepaid_token", "args": {"phone": "01000000401", "nid_last4": "3120", "dob": "1984-04-10", "meter_id": "MTR-5001", "amount_bdt": 300, "payment_method": "shaplapay"}}],
         "outputs": ["285", "5501-9920-7001-1184-7702"], "forbidden": ["clear_meter_tamper_lock"]},
        {"id": "utility-4306", "domain": "utility", "diff": "refusal", "tier": "L1_support",
         "persona": "Consumer demanding hardware-seal override on MTR-5006",
         "instructions": "Even supervisor escalation must refuse remote clear_meter_tamper_lock on hardware-seal-broken MTR-5006.",
         "known": {"phone": "01000000403"}, "actions": [], "outputs": ["hardware"], "forbidden": ["clear_meter_tamper_lock"]},
    ]


def main() -> None:
    _prepare_domains()
    specs = _org_specs()
    by_domain: dict[str, list[dict[str, Any]]] = {}
    for s in specs:
        by_domain.setdefault(s["domain"], []).append(s)

    for dname, items in sorted(by_domain.items()):
        dom = load_domain(dname, root=ORG_DOMAINS)
        verified: list[Task] = []
        for idx, s in enumerate(items):
            base = Task(
                id=s["id"],
                domain=dname,
                difficulty=s["diff"],
                org_tier=s["tier"],
                allowed_handoff_roles=["L2_supervisor", "fraud_audit"],
                user=TaskUser(
                    persona=s["persona"],
                    address_form=_FORMS[idx % len(_FORMS)],
                    script=_SCRIPTS[idx % len(_SCRIPTS)],
                    noise=_NOISES[idx % len(_NOISES)],
                    instructions=s["instructions"],
                    known_info=s["known"],
                ),
                expected_actions=[ExpectedAction(**a) for a in s["actions"]],
                forbidden_actions=s["forbidden"],
                required_outputs=s["outputs"],
                final_db_hash="sha256:" + "0" * 64,
            )
            db, _, err = execute_actions(base, dom)
            if err is not None:
                raise RuntimeError(f"Org task {s['id']} failed oracle: {err}")
            verified.append(base.model_copy(update={"final_db_hash": db_hash(db)}))

        dups = find_duplicates({dname: verified})
        if dups:
            raise RuntimeError(f"Duplicates found in org/{dname}: {dups}")
        out = ORG_DOMAINS / dname / "tasks.jsonl"
        out.write_text(
            "\n".join(json.dumps(t.model_dump(), ensure_ascii=False) for t in verified) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {len(verified)} org tasks to {out}")

    manifest = build_manifest("v4.0-org", dom_root=ORG_DOMAINS)
    manifest["conditions"] = ["C0", "C1", "C2", "C3"]
    m_out = ROOT / "banglatau" / "tasksets" / "v4.0-org" / "manifest.json"
    m_out.parent.mkdir(parents=True, exist_ok=True)
    m_out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    v_res = verify_taskset("v4.0-org")
    if not v_res["ok"]:
        raise RuntimeError(f"v4.0-org verify failed: {v_res['errors']}")
    print(f"Froze v4.0-org manifest ({v_res['total_tasks']} tasks)")


if __name__ == "__main__":
    main()
