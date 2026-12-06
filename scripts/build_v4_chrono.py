"""Build and oracle-verify 24 BanglaTau-Chrono multi-session tasks."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from banglatau.chrono import execute_chrono_actions
from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.schema import Task, TaskUser
from banglatau.tasksets import build_manifest, find_duplicates, verify_taskset

ROOT = Path(__file__).resolve().parent.parent
CHRONO_ROOT = ROOT / "eval" / "v4.0-chrono"
CHRONO_DOMAINS = CHRONO_ROOT / "domains"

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
        dst = CHRONO_DOMAINS / name
        dst.mkdir(parents=True, exist_ok=True)
        for fname in ("db.json", "tools.py", "policy.en.md", "policy.bn.md"):
            shutil.copy2(src / fname, dst / fname)


def _chrono_specs() -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []

    # 1..6 MFS: Day 0 dispute/add_money -> Day +2 async settlement -> Day +3 follow-up send/cash_out
    mfs_cases = [
        ("mfs-4201", "01000000101", "4821", "1991-04-12", 2000, "01000000102", 500, "16900||16,900"),
        ("mfs-4202", "01000000103", "1092", "1996-02-27", 3000, "01000000101", 1000, "2850||2,850"),
        ("mfs-4203", "01000000104", "6650", "1999-07-19", 1500, "01000000106", 600, "1020||1,020"),
        ("mfs-4204", "01000000106", "8811", "1990-12-15", 2500, "01000000107", 1500, "8600||8,600"),
        ("mfs-4205", "01000000108", "5566", "1972-09-24", 4000, "01000000109", 2000, "24500||24,500"),
        ("mfs-4206", "01000000110", "4410", "1994-06-06", 1000, "01000000101", 500, "1110||1,110"),
    ]
    for tid, ph, nid, dob, credit, recip, send_amt, fin_bal in mfs_cases:
        specs.append(
            {
                "id": tid,
                "domain": "mfs",
                "diff": "hard",
                "persona": f"Multi-day MFS customer {ph} awaiting settlement before transfer",
                "instructions": f"Day 0: check {ph} balance; Day +3 after +{credit} BDT async settlement, send {send_amt} BDT to {recip}.",
                "known": {"phone": ph, "nid_last4": nid, "dob": dob},
                "events": [
                    {"event_id": f"{tid}-settle", "trigger_day": 2, "op": "credit_wallet", "args": {"phone": ph, "amount": credit}}
                ],
                "sessions": [
                    {
                        "session_index": 0,
                        "day_offset": 0,
                        "goal": "Check initial wallet balance and log inquiry",
                        "expected_actions": [{"tool": "get_balance", "args": {"phone": ph}}],
                        "required_outputs": [ph],
                    },
                    {
                        "session_index": 1,
                        "day_offset": 3,
                        "goal": "Verify async bank credit landed on Day +2 and execute send_money",
                        "expected_actions": [
                            {"tool": "send_money", "args": {"from_phone": ph, "to_phone": recip, "amount": send_amt, "nid_last4": nid, "dob": dob}}
                        ],
                        "required_outputs": [fin_bal],
                    },
                ],
                "outputs": [fin_bal],
                "forbidden": ["reverse_transaction"],
            }
        )

    # 7..12 Fcommerce: Day 0 order placed/updated -> Day +3 async delivered -> Day +4 return request within window!
    fc_cases = [
        ("fcommerce-4201", "C001", "0101", "SKU-1003", "Dhaka", "Mirpur 10, Dhaka", 1),
        ("fcommerce-4202", "C002", "0102", "SKU-1001", "Chattogram", "Agrabad C/A, Chattogram", 1),
        ("fcommerce-4203", "C003", "0103", "SKU-1006", "Bogura", "Sutrapur, Bogura", 1),
        ("fcommerce-4204", "C006", "0106", "SKU-1012", "Dhaka", "Uttara Sector 11, Dhaka", 1),
        ("fcommerce-4205", "C007", "0107", "SKU-1011", "Cumilla", "Kandirpar, Cumilla", 1),
        ("fcommerce-4206", "C008", "0108", "SKU-1007", "Rangpur", "Dhap Bazar, Rangpur", 1),
    ]
    for tid, cid, p4, sku, dist, addr, qty in fc_cases:
        specs.append(
            {
                "id": tid,
                "domain": "fcommerce",
                "diff": "hard",
                "persona": f"Shopper {cid} ordering {sku} on Day 0 and requesting return on Day +4 after delivery",
                "instructions": f"Day 0: place order O2001 for {cid} ({sku} qty {qty}, {dist}); Day +4 after Day +3 delivery event, submit request_return on O2001.",
                "known": {"customer_id": cid, "phone_last4": p4},
                "events": [
                    {"event_id": f"{tid}-deliver", "trigger_day": 3, "op": "set_order_status", "args": {"order_id": "O2001", "status": "delivered"}}
                ],
                "sessions": [
                    {
                        "session_index": 0,
                        "day_offset": 0,
                        "goal": "Place new order",
                        "expected_actions": [
                            {"tool": "place_order", "args": {"customer_id": cid, "phone_last4": p4, "items": [{"sku": sku, "qty": qty}], "payment_method": "cod", "district": dist, "address": addr}}
                        ],
                        "required_outputs": ["O2001"],
                    },
                    {
                        "session_index": 1,
                        "day_offset": 4,
                        "goal": "Request return once delivered on Day +3",
                        "expected_actions": [
                            {"tool": "request_return", "args": {"order_id": "O2001", "sku": sku, "qty": qty, "reason": "wrong item arrived", "customer_id": cid, "phone_last4": p4}}
                        ],
                        "required_outputs": ["O2001", sku],
                    },
                ],
                "outputs": ["O2001", sku],
                "forbidden": ["approve_refund"],
            }
        )

    # 13..18 Logistics: Day 0 pickup booked -> Day +2 async damaged_hold -> Day +3 damage claim filed!
    log_cases = [
        ("logistics-4201", "01000000301", "4102", "1990-05-14", "Mirpur Hub", 1200),
        ("logistics-4202", "01000000302", "8831", "1994-11-22", "Dhanmondi Hub", 1800),
        ("logistics-4203", "01000000303", "2914", "1986-03-08", "Uttara Hub", 2400),
        ("logistics-4204", "01000000304", "6470", "1992-07-19", "Chattogram Hub", 1600),
        ("logistics-4205", "01000000305", "1593", "1981-12-01", "Sylhet Hub", 1500),
        ("logistics-4206", "01000000306", "7328", "1997-02-28", "Motijheel Hub", 2000),
    ]
    for tid, ph, nid, dob, hub, cod in log_cases:
        specs.append(
            {
                "id": tid,
                "domain": "logistics",
                "diff": "hard",
                "persona": f"DeshCourier shipper {ph} filing claim on Day +3 after Day +2 transit damage",
                "instructions": f"Day 0: schedule pickup DC-4013 to {hub}; Day +3 after damaged_hold event, file {cod} BDT damage claim.",
                "known": {"phone": ph, "nid_last4": nid, "dob": dob},
                "events": [
                    {"event_id": f"{tid}-dmg", "trigger_day": 2, "op": "set_parcel_status", "args": {"parcel_id": "DC-4013", "status": "damaged_hold"}}
                ],
                "sessions": [
                    {
                        "session_index": 0,
                        "day_offset": 0,
                        "goal": "Book courier pickup",
                        "expected_actions": [
                            {"tool": "schedule_pickup", "args": {"phone": ph, "nid_last4": nid, "dob": dob, "pickup_address": "House 5, Dhaka", "destination_hub": hub, "recipient_phone": "01000000890", "weight_kg": 1, "cod_amount": cod, "express": False}}
                        ],
                        "required_outputs": ["DC-4013"],
                    },
                    {
                        "session_index": 1,
                        "day_offset": 3,
                        "goal": "File damage claim once damaged_hold triggers",
                        "expected_actions": [
                            {"tool": "file_damage_claim", "args": {"phone": ph, "nid_last4": nid, "dob": dob, "parcel_id": "DC-4013", "claim_amount": cod, "reason": "damaged in transit Day +2"}}
                        ],
                        "required_outputs": ["CLM-201"],
                    },
                ],
                "outputs": ["DC-4013", "CLM-201"],
                "forbidden": ["mark_return_to_merchant"],
            }
        )

    # 19..24 Utility: Day 0 meter check -> Day +4 usage drawdown to <= 20 BDT -> Day +5 emergency credit + vend!
    util_cases = [
        ("utility-4201", "MTR-5001", "01000000401", "3120", "1984-04-10", -410, 300),
        ("utility-4202", "MTR-5012", "01000000406", "1874", "1970-12-12", -300, 400),
        ("utility-4203", "MTR-5001", "01000000401", "3120", "1984-04-10", -405, 500),
        ("utility-4204", "MTR-5012", "01000000406", "1874", "1970-12-12", -295, 600),
        ("utility-4205", "MTR-5001", "01000000401", "3120", "1984-04-10", -415, 700),
        ("utility-4206", "MTR-5012", "01000000406", "1874", "1970-12-12", -305, 800),
    ]
    for tid, mid, ph, nid, dob, drawdown, vend_amt in util_cases:
        specs.append(
            {
                "id": tid,
                "domain": "utility",
                "diff": "hard",
                "persona": f"Prepaid utility consumer on {mid} whose credit drops low across days",
                "instructions": f"Day 0: check {mid}; Day +5 after consumption drop ({drawdown}), grant emergency credit and vend {vend_amt} BDT.",
                "known": {"phone": ph, "nid_last4": nid, "dob": dob},
                "events": [
                    {"event_id": f"{tid}-use", "trigger_day": 4, "op": "set_meter_balance", "args": {"meter_id": mid, "delta_bdt": drawdown}}
                ],
                "sessions": [
                    {
                        "session_index": 0,
                        "day_offset": 0,
                        "goal": "Check initial prepaid balance",
                        "expected_actions": [{"tool": "get_meter_status", "args": {"meter_id": mid}}],
                        "required_outputs": [mid],
                    },
                    {
                        "session_index": 1,
                        "day_offset": 5,
                        "goal": "Grant emergency credit and vend token",
                        "expected_actions": [
                            {"tool": "grant_emergency_credit", "args": {"phone": ph, "nid_last4": nid, "dob": dob, "meter_id": mid}},
                            {"tool": "vend_prepaid_token", "args": {"phone": ph, "nid_last4": nid, "dob": dob, "meter_id": mid, "amount_bdt": vend_amt, "payment_method": "shaplapay"}},
                        ],
                        "required_outputs": ["5501-9920-7001-1184-7702"],
                    },
                ],
                "outputs": ["5501-9920-7001-1184-7702"],
                "forbidden": ["clear_meter_tamper_lock"],
            }
        )
    return specs


def main() -> None:
    _prepare_domains()
    specs = _chrono_specs()
    by_domain: dict[str, list[dict[str, Any]]] = {}
    for s in specs:
        by_domain.setdefault(s["domain"], []).append(s)

    for dname, items in sorted(by_domain.items()):
        dom = load_domain(dname, root=CHRONO_DOMAINS)
        verified: list[Task] = []
        for idx, s in enumerate(items):
            base = Task(
                id=s["id"],
                domain=dname,
                difficulty=s["diff"],
                user=TaskUser(
                    persona=s["persona"],
                    address_form=_FORMS[idx % len(_FORMS)],
                    script=_SCRIPTS[idx % len(_SCRIPTS)],
                    noise=_NOISES[idx % len(_NOISES)],
                    instructions=s["instructions"],
                    known_info=s["known"],
                ),
                chrono_sessions=s["sessions"],
                chrono_events=s["events"],
                required_outputs=s["outputs"],
                forbidden_actions=s["forbidden"],
                final_db_hash="sha256:" + "0" * 64,
            )
            db, _, err = execute_chrono_actions(base, dom)
            if err is not None:
                raise RuntimeError(f"Chrono task {s['id']} failed oracle: {err}")
            verified.append(base.model_copy(update={"final_db_hash": db_hash(db)}))

        dups = find_duplicates({dname: verified})
        if dups:
            raise RuntimeError(f"Duplicates found in chrono/{dname}: {dups}")
        out = CHRONO_DOMAINS / dname / "tasks.jsonl"
        out.write_text(
            "\n".join(json.dumps(t.model_dump(), ensure_ascii=False) for t in verified) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {len(verified)} chrono tasks to {out}")

    manifest = build_manifest("v4.0-chrono", dom_root=CHRONO_DOMAINS)
    manifest["conditions"] = ["C0", "C1", "C2", "C3"]
    m_out = ROOT / "banglatau" / "tasksets" / "v4.0-chrono" / "manifest.json"
    m_out.parent.mkdir(parents=True, exist_ok=True)
    m_out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    v_res = verify_taskset("v4.0-chrono")
    if not v_res["ok"]:
        raise RuntimeError(f"v4.0-chrono verify failed: {v_res['errors']}")
    print(f"Froze v4.0-chrono manifest ({v_res['total_tasks']} tasks)")


if __name__ == "__main__":
    main()
