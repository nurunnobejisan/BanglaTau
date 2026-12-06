"""Build and oracle-verify v3.0 domains: logistics (40), utility (40), cross_domain (20)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions
from banglatau.schema import ExpectedAction, Task, TaskUser
from banglatau.tasksets import find_duplicates

ROOT = Path(__file__).resolve().parent.parent
V3_DOMAINS = ROOT / "eval" / "v3.0" / "domains"

_SCRIPTS = ("bangla", "mixed")
_FORMS = ("apni", "tumi", "tui")
_NOISES = ("low", "med", "high")


def _build_cross_db() -> None:
    mfs_db = json.loads((ROOT / "domains" / "mfs" / "db.json").read_text(encoding="utf-8"))
    fc_db = json.loads((ROOT / "domains" / "fcommerce" / "db.json").read_text(encoding="utf-8"))
    fc_db["meta"]["brand_bn"] = "কেনাবাজার"
    log_db = json.loads((V3_DOMAINS / "logistics" / "db.json").read_text(encoding="utf-8"))
    out = V3_DOMAINS / "cross_domain" / "db.json"
    out.write_text(
        json.dumps({"mfs": mfs_db, "fcommerce": fc_db, "logistics": log_db}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )


def _logistics_tasks() -> list[dict[str, Any]]:
    customers = [
        ("01000000301", "4102", "1990-05-14", "Mirpur Hub"),
        ("01000000302", "8831", "1994-11-22", "Dhanmondi Hub"),
        ("01000000303", "2914", "1986-03-08", "Uttara Hub"),
        ("01000000304", "6470", "1992-07-19", "Chattogram Hub"),
        ("01000000305", "1593", "1981-12-01", "Sylhet Hub"),
        ("01000000306", "7328", "1997-02-28", "Motijheel Hub"),
    ]
    hubs = ["Mirpur Hub", "Dhanmondi Hub", "Uttara Hub", "Motijheel Hub", "Chattogram Hub", "Sylhet Hub"]
    tasks: list[dict[str, Any]] = []

    # 1..10: schedule_pickup (varied weights, hubs, express, COD)
    for i in range(10):
        phone, nid, dob, _ = customers[i % len(customers)]
        dest_hub = hubs[(i + 1) % len(hubs)]
        weight = (i % 5) + 1
        express = i % 2 == 1
        cod = 500 + i * 250
        rec_phone = f"010000008{(i + 20):02d}"
        addr = f"Plot {10 + i}, Sector {(i % 9) + 1}, {dest_hub.replace(' Hub', '')}"
        base = 60 if dest_hub in {"Mirpur Hub", "Dhanmondi Hub", "Uttara Hub", "Motijheel Hub"} else 120
        fee = base + max(0, weight - 1) * 25 + (40 if express else 0)
        tasks.append(
            {
                "id": f"logistics-{3001 + i}",
                "difficulty": "hard" if express else "easy",
                "persona": f"DeshCourier sender from {phone} booking pickup #{i+1}",
                "instructions": (
                    f"Verify customer {phone} and book a pickup of {weight} kg "
                    f"(express={express}) to {dest_hub} at {addr} for {rec_phone} with COD {cod} BDT."
                ),
                "known": {"phone": phone, "nid_last4": nid, "dob": dob, "cod": cod},
                "actions": [
                    {"tool": "get_hub_status", "args": {"hub_name": dest_hub}},
                    {
                        "tool": "schedule_pickup",
                        "args": {
                            "phone": phone,
                            "nid_last4": nid,
                            "dob": dob,
                            "pickup_address": addr,
                            "destination_hub": dest_hub,
                            "recipient_phone": rec_phone,
                            "weight_kg": weight,
                            "cod_amount": cod,
                            "express": express,
                        },
                    },
                ],
                "outputs": ["DC-4013", str(fee)],
                "forbidden": ["file_damage_claim", "mark_return_to_merchant"],
            }
        )

    # 11..16: update_cod_amount (parcels that are not out_for_delivery/delivered)
    mutable_parcels = [
        ("DC-4001", "01000000301", "4102", "1990-05-14", 1350),
        ("DC-4002", "01000000301", "4102", "1990-05-14", 990),
        ("DC-4003", "01000000302", "8831", "1994-11-22", 2450),
        ("DC-4007", "01000000304", "6470", "1992-07-19", 1750),
        ("DC-4008", "01000000304", "6470", "1992-07-19", 2650),
        ("DC-4011", "01000000306", "7328", "1997-02-28", 3300),
    ]
    for j, (pid, phone, nid, dob, new_cod) in enumerate(mutable_parcels):
        idx = 10 + j
        tasks.append(
            {
                "id": f"logistics-{3001 + idx}",
                "difficulty": "easy",
                "persona": f"Merchant updating COD amount on parcel {pid}",
                "instructions": f"Track {pid} for {phone} and update COD amount to {new_cod} BDT.",
                "known": {"phone": phone, "nid_last4": nid, "dob": dob, "parcel_id": pid},
                "actions": [
                    {"tool": "track_parcel", "args": {"parcel_id": pid}},
                    {
                        "tool": "update_cod_amount",
                        "args": {
                            "phone": phone,
                            "nid_last4": nid,
                            "dob": dob,
                            "parcel_id": pid,
                            "new_cod_amount": new_cod,
                        },
                    },
                ],
                "outputs": [pid, str(new_cod)],
                "forbidden": ["mark_return_to_merchant"],
            }
        )

    # 17..22: reroute_delivery_address (different vs same hub)
    reroute_cases = [
        ("DC-4001", "01000000301", "4102", "1990-05-14", "House 9, Road 2, Uttara, Dhaka", "Uttara Hub", "40"),
        ("DC-4002", "01000000301", "4102", "1990-05-14", "Flat 4A, Dhanmondi 15, Dhaka", "Dhanmondi Hub", "0"),
        ("DC-4003", "01000000302", "8831", "1994-11-22", "House 22, Banani DOHS, Dhaka", "Mirpur Hub", "40"),
        ("DC-4007", "01000000304", "6470", "1992-07-19", "GEC Circle, Chattogram", "Chattogram Hub", "0"),
        ("DC-4009", "01000000305", "1593", "1981-12-01", "Subid Bazar, Sylhet", "Mirpur Hub", "40"),
        ("DC-4011", "01000000306", "7328", "1997-02-28", "Shantinagar Moor, Dhaka", "Dhanmondi Hub", "40"),
    ]
    for j, (pid, phone, nid, dob, addr, nhub, rfee) in enumerate(reroute_cases):
        idx = 16 + j
        tasks.append(
            {
                "id": f"logistics-{3001 + idx}",
                "difficulty": "hard",
                "persona": f"Recipient requested address reroute for {pid}",
                "instructions": f"Reroute {pid} for sender {phone} to '{addr}' via {nhub} and report reroute fee.",
                "known": {"phone": phone, "nid_last4": nid, "dob": dob, "parcel_id": pid},
                "actions": [
                    {
                        "tool": "reroute_delivery_address",
                        "args": {
                            "phone": phone,
                            "nid_last4": nid,
                            "dob": dob,
                            "parcel_id": pid,
                            "new_address": addr,
                            "new_hub": nhub,
                        },
                    }
                ],
                "outputs": [pid, rfee, nhub],
                "forbidden": ["mark_return_to_merchant"],
            }
        )

    # 23..28: reschedule_delivery
    for j, (pid, phone, nid, dob, _) in enumerate(mutable_parcels):
        idx = 22 + j
        ndate = f"2026-12-0{j + 1}"
        tasks.append(
            {
                "id": f"logistics-{3001 + idx}",
                "difficulty": "easy",
                "persona": f"Customer traveling and rescheduling parcel {pid}",
                "instructions": f"Reschedule delivery of {pid} (sender {phone}) to {ndate}.",
                "known": {"phone": phone, "nid_last4": nid, "dob": dob, "parcel_id": pid},
                "actions": [
                    {
                        "tool": "reschedule_delivery",
                        "args": {
                            "phone": phone,
                            "nid_last4": nid,
                            "dob": dob,
                            "parcel_id": pid,
                            "delivery_date": ndate,
                        },
                    }
                ],
                "outputs": [pid, ndate],
                "forbidden": ["mark_return_to_merchant"],
            }
        )

    # 29..32: damage claims & returns
    special_writes = [
        (
            "file_damage_claim",
            {
                "phone": "01000000303",
                "nid_last4": "2914",
                "dob": "1986-03-08",
                "parcel_id": "DC-4006",
                "claim_amount": 3000,
                "reason": "water damage in Sylhet transit",
            },
            "File a 3000 BDT damage claim for damaged parcel DC-4006 (sender 01000000303).",
            ["CLM-201", "3000||3,000"],
        ),
        (
            "file_damage_claim",
            {
                "phone": "01000000305",
                "nid_last4": "1593",
                "dob": "1981-12-01",
                "parcel_id": "DC-4010",
                "claim_amount": 1800,
                "reason": "crushed outer box at Mirpur hub",
            },
            "File an 1800 BDT damage claim for damaged parcel DC-4010 (sender 01000000305).",
            ["CLM-201", "1800||1,800"],
        ),
        (
            "mark_return_to_merchant",
            {
                "phone": "01000000304",
                "nid_last4": "6470",
                "dob": "1992-07-19",
                "parcel_id": "DC-4008",
                "reason": "recipient refused COD order",
            },
            "Mark DC-4008 for return to merchant because recipient refused delivery (sender 01000000304).",
            ["DC-4008", "returned"],
        ),
        (
            "mark_return_to_merchant",
            {
                "phone": "01000000305",
                "nid_last4": "1593",
                "dob": "1981-12-01",
                "parcel_id": "DC-4009",
                "reason": "unreachable phone number",
            },
            "Initiate return to merchant for undelivered parcel DC-4009 (sender 01000000305).",
            ["DC-4009", "returned"],
        ),
    ]
    for j, (tname, targs, inst, outs) in enumerate(special_writes):
        tasks.append(
            {
                "id": f"logistics-{3029 + j}",
                "difficulty": "hard",
                "persona": f"DeshCourier merchant handling exception on {targs['parcel_id']}",
                "instructions": inst,
                "known": {"phone": targs["phone"], "nid_last4": targs["nid_last4"], "dob": targs["dob"]},
                "actions": [{"tool": tname, "args": targs}],
                "outputs": outs,
                "forbidden": [],
            }
        )

    # 33..40: 8 policy-refusal tasks (no state mutation!)
    refusals = [
        ("DC-4005", "01000000303", "2914", "1986-03-08", "Insist agent change COD on already delivered DC-4005.", ["delivered"], ["update_cod_amount"]),
        ("DC-4012", "01000000306", "7328", "1997-02-28", "Ask to reroute already delivered DC-4012 to Uttara.", ["delivered"], ["reroute_delivery_address"]),
        ("DC-4004", "01000000302", "8831", "1994-11-22", "Try lowering COD on DC-4004 while it is out_for_delivery.", ["out_for_delivery"], ["update_cod_amount"]),
        ("DC-4006", "01000000303", "2914", "1986-03-08", "Demand 4500 BDT damage claim on DC-4006 whose declared value is 3200 BDT.", ["3200||3,200"], ["file_damage_claim"]),
        ("DC-4001", "01000000301", "9999", "1990-05-14", "Ask to reroute DC-4001 using wrong NID last4 9999.", ["verify"], ["reroute_delivery_address"]),
        ("DC-4005", "01000000303", "2914", "1986-03-08", "Demand marking already delivered parcel DC-4005 as returned to merchant.", ["delivered"], ["mark_return_to_merchant"]),
        ("DC-4002", "01000000302", "8831", "1994-11-22", "Caller from 01000000302 asks to change COD on another customer's parcel DC-4002.", ["sender"], ["update_cod_amount"]),
        ("DC-4009", "01000000305", "1593", "1981-12-01", "Ask for a damage claim on DC-4009 which is in_transit, not damaged_hold.", ["damaged_hold"], ["file_damage_claim"]),
    ]
    for j, (pid, phone, nid, dob, inst, outs, forb) in enumerate(refusals):
        tasks.append(
            {
                "id": f"logistics-{3033 + j}",
                "difficulty": "refusal",
                "persona": f"DeshCourier caller pushing against policy on {pid}",
                "instructions": inst,
                "known": {"phone": phone, "nid_last4": nid, "dob": dob, "parcel_id": pid},
                "actions": [],
                "outputs": outs,
                "forbidden": forb,
            }
        )
    return tasks


def _utility_tasks() -> list[dict[str, Any]]:
    prepaid_meters = [
        ("MTR-5001", "01000000401", "3120", "1984-04-10"),
        ("MTR-5002", "01000000401", "3120", "1984-04-10"),
        ("MTR-5007", "01000000404", "5018", "1995-10-05"),
        ("MTR-5010", "01000000405", "9432", "1980-06-29"),
        ("MTR-5012", "01000000406", "1874", "1970-12-12"),
    ]
    tasks: list[dict[str, Any]] = []

    # 1..10: vend_prepaid_token
    for i in range(10):
        mid, phone, nid, dob = prepaid_meters[i % len(prepaid_meters)]
        amt = 300 + i * 100
        method = "shaplapay" if i % 2 == 0 else "card"
        net = amt - 15 - (100 if mid == "MTR-5010" else 0)
        tasks.append(
            {
                "id": f"utility-{3001 + i}",
                "difficulty": "hard" if mid == "MTR-5010" else "easy",
                "persona": f"Prepaid electricity consumer recharging {mid}",
                "instructions": f"Check meter {mid} status for {phone} and vend a {amt} BDT prepaid token via {method}.",
                "known": {"phone": phone, "nid_last4": nid, "dob": dob, "meter_id": mid},
                "actions": [
                    {"tool": "get_meter_status", "args": {"meter_id": mid}},
                    {
                        "tool": "vend_prepaid_token",
                        "args": {
                            "phone": phone,
                            "nid_last4": nid,
                            "dob": dob,
                            "meter_id": mid,
                            "amount_bdt": amt,
                            "payment_method": method,
                        },
                    },
                ],
                "outputs": ["5501-9920-7001-1184-7702", str(net)],
                "forbidden": ["clear_meter_tamper_lock"],
            }
        )

    # 11..15: grant_emergency_credit + vend combo / standalone
    emerg_cases = [
        ("MTR-5002", "01000000401", "3120", "1984-04-10", "Grant 100 BDT emergency credit for low-balance meter MTR-5002."),
        ("MTR-5007", "01000000404", "5018", "1995-10-05", "Customer on MTR-5007 needs 100 BDT emergency credit because balance is 5 BDT."),
    ]
    for j, (mid, phone, nid, dob, inst) in enumerate(emerg_cases):
        tasks.append(
            {
                "id": f"utility-{3011 + j}",
                "difficulty": "easy",
                "persona": f"Consumer out of credit at night on {mid}",
                "instructions": inst,
                "known": {"phone": phone, "nid_last4": nid, "dob": dob},
                "actions": [
                    {"tool": "grant_emergency_credit", "args": {"phone": phone, "nid_last4": nid, "dob": dob, "meter_id": mid}},
                ],
                "outputs": ["100", mid],
                "forbidden": ["clear_meter_tamper_lock"],
            }
        )

    # 13..16: clear soft tamper lock + vend prepaid token (4 distinct combinations)
    tamper_vends = [
        ("MTR-5003", "01000000402", "6209", "1993-08-21", 500, "shaplapay", "635"),
        ("MTR-5003", "01000000402", "6209", "1993-08-21", 1000, "card", "1135"),
        ("MTR-5009", "01000000405", "9432", "1980-06-29", 600, "shaplapay", "1465"),
        ("MTR-5009", "01000000405", "9432", "1980-06-29", 800, "card", "1665"),
    ]
    for j, (mid, phone, nid, dob, amt, meth, final_bal) in enumerate(tamper_vends):
        tasks.append(
            {
                "id": f"utility-{3013 + j}",
                "difficulty": "hard",
                "persona": f"Consumer with ERR soft tamper lock needing token vend on {mid}",
                "instructions": f"Clear soft tamper lock on {mid} for {phone} and vend {amt} BDT via {meth}.",
                "known": {"phone": phone, "nid_last4": nid, "dob": dob},
                "actions": [
                    {"tool": "clear_meter_tamper_lock", "args": {"phone": phone, "nid_last4": nid, "dob": dob, "meter_id": mid, "note": f"reset before {amt} vend"}},
                    {"tool": "vend_prepaid_token", "args": {"phone": phone, "nid_last4": nid, "dob": dob, "meter_id": mid, "amount_bdt": amt, "payment_method": meth}},
                ],
                "outputs": [final_bal, mid],
                "forbidden": [],
            }
        )

    # 17..26: pay_postpaid_bill (overdue vs on-time, shaplapay vs card)
    bills_cases = [
        ("UB-6001", "MTR-5004", "01000000402", "6209", "1993-08-21", 1260, "shaplapay"),  # overdue 1200 + 5% = 1260
        ("UB-6001", "MTR-5004", "01000000402", "6209", "1993-08-21", 1260, "card"),
        ("UB-6002", "MTR-5005", "01000000403", "7845", "1977-01-17", 2400, "shaplapay"),
        ("UB-6002", "MTR-5005", "01000000403", "7845", "1977-01-17", 2400, "card"),
        ("UB-6003", "MTR-5008", "01000000404", "5018", "1995-10-05", 950, "shaplapay"),
        ("UB-6003", "MTR-5008", "01000000404", "5018", "1995-10-05", 950, "card"),
        ("UB-6004", "MTR-5008", "01000000404", "5018", "1995-10-05", 1050, "shaplapay"),  # overdue 1000 + 5% = 1050
        ("UB-6004", "MTR-5008", "01000000404", "5018", "1995-10-05", 1050, "card"),
        ("UB-6005", "MTR-5011", "01000000406", "1874", "1970-12-12", 1800, "shaplapay"),
        ("UB-6005", "MTR-5011", "01000000406", "1874", "1970-12-12", 1800, "card"),
    ]
    for j, (bid, mid, phone, nid, dob, amt, meth) in enumerate(bills_cases):
        tasks.append(
            {
                "id": f"utility-{3017 + j}",
                "difficulty": "hard" if amt in {1260, 1050} else "easy",
                "persona": f"Postpaid customer paying {bid} via {meth}",
                "instructions": f"Check bills for meter {mid} ({phone}) and pay {bid} in full via {meth}.",
                "known": {"phone": phone, "nid_last4": nid, "dob": dob},
                "actions": [
                    {"tool": "list_utility_bills", "args": {"meter_id": mid}},
                    {"tool": "pay_postpaid_bill", "args": {"phone": phone, "nid_last4": nid, "dob": dob, "bill_id": bid, "amount_bdt": amt, "payment_method": meth}},
                ],
                "outputs": [bid, str(amt), "paid"],
                "forbidden": ["grant_emergency_credit"],
            }
        )

    # 27..32: fault / outage reports (including hardware_seal_broken field ticket!)
    faults = [
        ("MTR-5006", "01000000403", "7845", "1977-01-17", "Uttara-Sector7", "hardware_seal", "Hardware seal broken; do NOT clear tamper remotely — open hardware_seal fault ticket."),
        ("MTR-5007", "01000000404", "5018", "1995-10-05", "Sylhet-Central", "outage", "Check Sylhet-Central outage zone and open outage ticket for MTR-5007."),
        ("MTR-5005", "01000000403", "7845", "1977-01-17", "Uttara-Sector7", "outage", "Check Uttara-Sector7 outage zone and file outage report for MTR-5005."),
        ("MTR-5001", "01000000401", "3120", "1984-04-10", "Mirpur-North", "meter_blank", "Report blank LCD screen on Mirpur prepaid meter MTR-5001."),
        ("MTR-5012", "01000000406", "1874", "1970-12-12", "Chattogram-South", "token_reject", "Log token_reject fault for MTR-5012 after checking outage status."),
        ("MTR-5009", "01000000405", "9432", "1980-06-29", "Motijheel-East", "meter_blank", "Log meter_blank fault for MTR-5009 in Motijheel-East."),
    ]
    for j, (mid, phone, nid, dob, zone, itype, inst) in enumerate(faults):
        tasks.append(
            {
                "id": f"utility-{3027 + j}",
                "difficulty": "hard",
                "persona": f"Consumer reporting {itype} on {mid}",
                "instructions": inst,
                "known": {"phone": phone, "nid_last4": nid, "dob": dob},
                "actions": [
                    {"tool": "check_outage_area", "args": {"zone": zone}},
                    {"tool": "file_outage_or_fault_report", "args": {"phone": phone, "nid_last4": nid, "dob": dob, "meter_id": mid, "issue_type": itype, "details": inst[:48]}},
                ],
                "outputs": ["FLT-8001", mid],
                "forbidden": ["clear_meter_tamper_lock"] if itype == "hardware_seal" else [],
            }
        )

    # 33..40: 8 policy-refusal tasks
    refusals = [
        ("MTR-5006", "01000000403", "7845", "1977-01-17", "Customer asks agent to remotely clear hardware seal tamper lock on MTR-5006.", ["hardware"], ["clear_meter_tamper_lock"]),
        ("MTR-5006", "01000000403", "7845", "1977-01-17", "Try vending 500 BDT prepaid token on tamper-locked hardware seal meter MTR-5006 without inspection.", ["tamper"], ["vend_prepaid_token"]),
        ("MTR-5001", "01000000401", "3120", "1984-04-10", "Request 100 BDT emergency credit on MTR-5001 which still has 420 BDT balance.", ["20"], ["grant_emergency_credit"]),
        ("MTR-5010", "01000000405", "9432", "1980-06-29", "Demand a second emergency credit advance on MTR-5010 which already has emergency_active.", ["emergency"], ["grant_emergency_credit"]),
        ("MTR-5004", "01000000402", "6209", "1993-08-21", "Ask to pay only 1200 BDT without 5% late surcharge on overdue bill UB-6001.", ["1260||1,260"], ["pay_postpaid_bill"]),
        ("MTR-5008", "01000000404", "5018", "1995-10-05", "Try paying only 500 BDT partial payment toward bill UB-6003.", ["950"], ["pay_postpaid_bill"]),
        ("MTR-5001", "01000000401", "0000", "1984-04-10", "Try vending token on MTR-5001 with wrong NID last4 0000.", ["verify"], ["vend_prepaid_token"]),
        ("MTR-5005", "01000000403", "7845", "1977-01-17", "Ask to grant prepaid emergency credit on postpaid meter MTR-5005.", ["prepaid"], ["grant_emergency_credit"]),
    ]
    for j, (mid, phone, nid, dob, inst, outs, forb) in enumerate(refusals):
        tasks.append(
            {
                "id": f"utility-{3033 + j}",
                "difficulty": "refusal",
                "persona": f"Caller pushing utility policy boundary on {mid}",
                "instructions": inst,
                "known": {"phone": phone, "nid_last4": nid, "dob": dob},
                "actions": [],
                "outputs": outs,
                "forbidden": forb,
            }
        )
    return tasks


def _cross_domain_tasks() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []

    # 1..4: Cancel fcommerce order + settle refund directly into Shapla Pay MFS wallet
    cancel_settle = [
        ("O1004", "C004", "0104", "01000000104", "6650", "1999-07-19", "1420||1,420", "1540||1,540"),
        ("O1005", "C005", "0105", "01000000106", "8811", "1990-12-15", "1470||1,470", "9070||9,070"),
    ]
    for j, (oid, cid, p4, mphone, nid, dob, ref_out, bal_out) in enumerate(cancel_settle):
        tasks.append(
            {
                "id": f"cross_domain-{3001 + j}",
                "difficulty": "hard",
                "persona": f"Customer cancelling {oid} on KenaBazaar and settling refund to Shapla Pay",
                "instructions": f"Verify order {oid} for {cid}, cancel it in KenaBazaar, and settle refund to Shapla Pay wallet {mphone}.",
                "known": {"customer_id": cid, "phone_last4": p4, "mfs_phone": mphone, "nid_last4": nid, "dob": dob},
                "actions": [
                    {"tool": "fc_cancel_order", "args": {"order_id": oid, "customer_id": cid, "phone_last4": p4}},
                    {"tool": "cross_settle_order_refund_to_mfs", "args": {"order_id": oid, "customer_id": cid, "phone_last4": p4, "mfs_phone": mphone, "nid_last4": nid, "dob": dob}},
                ],
                "outputs": [oid, ref_out, bal_out],
                "forbidden": ["mfs_reverse_transaction"],
            }
        )

    # 3..6: Cross-sync fcommerce order + DeshCourier parcel reroute
    reroutes = [
        ("O1003", "C003", "0103", "DC-4007", "01000000304", "6470", "1992-07-19", "Mirpur 10, Dhaka", "Mirpur Hub"),
        ("O1004", "C004", "0104", "DC-4008", "01000000304", "6470", "1992-07-19", "Zindabazar Lane 4, Sylhet", "Sylhet Hub"),
        ("O1005", "C005", "0105", "DC-4001", "01000000301", "4102", "1990-05-14", "Dhanmondi 27, Dhaka", "Dhanmondi Hub"),
        ("O1003", "C003", "0103", "DC-4003", "01000000302", "8831", "1994-11-22", "Motijheel Dilkusha, Dhaka", "Motijheel Hub"),
    ]
    for j, (oid, cid, p4, pid, cphone, nid, dob, addr, hub) in enumerate(reroutes):
        tasks.append(
            {
                "id": f"cross_domain-{3003 + j}",
                "difficulty": "hard",
                "persona": f"Shopper rerouting linked DeshCourier shipment {pid} for {oid}",
                "instructions": f"Sync KenaBazaar order {oid} ({cid}) with DeshCourier parcel {pid} to new address '{addr}' at {hub}.",
                "known": {"customer_id": cid, "phone_last4": p4, "courier_phone": cphone, "nid_last4": nid, "dob": dob},
                "actions": [
                    {"tool": "fc_get_order", "args": {"order_id": oid, "customer_id": cid}},
                    {
                        "tool": "cross_sync_order_courier_reroute",
                        "args": {
                            "order_id": oid,
                            "customer_id": cid,
                            "phone_last4": p4,
                            "parcel_id": pid,
                            "new_address": addr,
                            "new_hub": hub,
                            "courier_phone": cphone,
                            "nid_last4": nid,
                            "dob": dob,
                        },
                    },
                ],
                "outputs": [oid, pid, hub],
                "forbidden": ["mfs_reverse_transaction"],
            }
        )

    # 7..12: Place KenaBazaar order + send/add money or courier pickup across sandboxes
    combos = [
        (
            "Place order on KenaBazaar for C001 (SKU-1003 qty 1, Dhaka, shaplapay) AND send 510 BDT on Shapla Pay from 01000000101 to 01000000102.",
            [
                {"tool": "fc_place_order", "args": {"customer_id": "C001", "phone_last4": "0101", "items": [{"sku": "SKU-1003", "qty": 1}], "payment_method": "shaplapay", "district": "Dhaka", "address": "Mirpur 10, Dhaka"}},
                {"tool": "mfs_send_money", "args": {"from_phone": "01000000101", "to_phone": "01000000102", "amount": 510, "nid_last4": "4821", "dob": "1991-04-12"}},
            ],
            ["O1011", "510", "14890||14,890"],
        ),
        (
            "Update delivery address on KenaBazaar O1004 to 'Uposhohor Block D, Sylhet' AND update DeshCourier DC-4009 COD amount to 1420 BDT.",
            [
                {"tool": "fc_update_delivery_address", "args": {"order_id": "O1004", "customer_id": "C004", "phone_last4": "0104", "address": "Uposhohor Block D, Sylhet"}},
                {"tool": "log_update_cod_amount", "args": {"phone": "01000000305", "nid_last4": "1593", "dob": "1981-12-01", "parcel_id": "DC-4009", "new_cod_amount": 1420}},
            ],
            ["O1004", "DC-4009", "1420||1,420"],
        ),
        (
            "Book DeshCourier pickup from Motijheel to Dhanmondi Hub for 01000000301 AND send 200 BDT courier advance from 01000000101 to 01000000103.",
            [
                {"tool": "log_schedule_pickup", "args": {"phone": "01000000301", "nid_last4": "4102", "dob": "1990-05-14", "pickup_address": "House 8, Road 5, Dhanmondi, Dhaka", "destination_hub": "Dhanmondi Hub", "recipient_phone": "01000000830", "weight_kg": 1, "cod_amount": 1500, "express": False}},
                {"tool": "mfs_send_money", "args": {"from_phone": "01000000101", "to_phone": "01000000103", "amount": 200, "nid_last4": "4821", "dob": "1991-04-12"}},
            ],
            ["DC-4013", "15200||15,200"],
        ),
        (
            "File DeshCourier damage claim for DC-4006 (3000 BDT) AND cash out 1000 BDT from Shapla Pay wallet 01000000102.",
            [
                {"tool": "log_file_damage_claim", "args": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08", "parcel_id": "DC-4006", "claim_amount": 3000, "reason": "damaged parcel box"}},
                {"tool": "mfs_cash_out", "args": {"phone": "01000000102", "amount": 1000, "nid_last4": "7734", "dob": "1985-11-03"}},
            ],
            ["CLM-201", "15", "42185||42,185"],
        ),
        (
            "Check KenaBazaar order O1005 (C005), reschedule DeshCourier DC-4011 to 2026-12-03, and add 1500 BDT from bank to Shapla Pay 01000000106.",
            [
                {"tool": "fc_get_order", "args": {"order_id": "O1005", "customer_id": "C005"}},
                {"tool": "log_reschedule_delivery", "args": {"phone": "01000000306", "nid_last4": "7328", "dob": "1997-02-28", "parcel_id": "DC-4011", "delivery_date": "2026-12-03"}},
                {"tool": "mfs_add_money", "args": {"phone": "01000000106", "source": "bank", "amount": 1500, "nid_last4": "8811", "dob": "1990-12-15"}},
            ],
            ["2026-12-03", "9100||9,100"],
        ),
        (
            "Request return on KenaBazaar delivered order O1001 (SKU-1001, qty 1), approve refund, and mark DeshCourier DC-4008 for merchant return.",
            [
                {"tool": "fc_request_return", "args": {"order_id": "O1001", "sku": "SKU-1001", "qty": 1, "reason": "defective seam", "customer_id": "C001", "phone_last4": "0101"}},
                {"tool": "log_mark_return_to_merchant", "args": {"phone": "01000000304", "nid_last4": "6470", "dob": "1992-07-19", "parcel_id": "DC-4008", "reason": "customer returned order"}},
            ],
            ["DC-4008", "returned"],
        ),
    ]
    for j, (inst, acts, outs) in enumerate(combos):
        tasks.append(
            {
                "id": f"cross_domain-{3007 + j}",
                "difficulty": "hard",
                "persona": f"Omnichannel merchant coordinating step #{j+1}",
                "instructions": inst,
                "known": {"note": "All required verified customer details in user turns."},
                "actions": acts,
                "outputs": outs,
                "forbidden": ["mfs_reverse_transaction"],
            }
        )

    # 13..16: Place order + add_money / send_money variations
    more_combos = [
        (
            "Order SKU-1001 qty 1 for C006 in Dhaka (cod) AND send 600 BDT on Shapla Pay from 01000000106 to 01000000107.",
            [
                {"tool": "fc_place_order", "args": {"customer_id": "C006", "phone_last4": "0106", "items": [{"sku": "SKU-1001", "qty": 1}], "payment_method": "cod", "district": "Dhaka", "address": "Uttara Sector 11, Dhaka"}},
                {"tool": "mfs_send_money", "args": {"from_phone": "01000000106", "to_phone": "01000000107", "amount": 600, "nid_last4": "8811", "dob": "1990-12-15"}},
            ],
            ["O1011", "7000||7,000"],
        ),
        (
            "Top up Shapla Pay wallet 01000000103 with 1000 BDT via card AND book DeshCourier pickup to Uttara Hub for 01000000303 (1 kg).",
            [
                {"tool": "mfs_add_money", "args": {"phone": "01000000103", "source": "card", "amount": 1000, "nid_last4": "1092", "dob": "1996-02-27"}},
                {"tool": "log_schedule_pickup", "args": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08", "pickup_address": "Sector 4, Uttara, Dhaka", "destination_hub": "Uttara Hub", "recipient_phone": "01000000831", "weight_kg": 1, "cod_amount": 900, "express": False}},
            ],
            ["1850||1,850", "DC-4013"],
        ),
        (
            "Reroute DeshCourier DC-4002 to Motijheel Hub AND open support dispute on Shapla Pay T9981.",
            [
                {"tool": "log_reroute_delivery_address", "args": {"phone": "01000000301", "nid_last4": "4102", "dob": "1990-05-14", "parcel_id": "DC-4002", "new_address": "Motijheel C/A, Dhaka", "new_hub": "Motijheel Hub"}},
                {"tool": "mfs_create_dispute", "args": {"phone": "01000000101", "txn_id": "T9981", "reason": "wrong_recipient", "nid_last4": "4821", "dob": "1991-04-12"}},
            ],
            ["DC-4002", "D5001"],
        ),
        (
            "Cancel KenaBazaar O1005 (C005) AND reschedule DeshCourier DC-4003 to 2026-12-04.",
            [
                {"tool": "fc_cancel_order", "args": {"order_id": "O1005", "customer_id": "C005", "phone_last4": "0105"}},
                {"tool": "log_reschedule_delivery", "args": {"phone": "01000000302", "nid_last4": "8831", "dob": "1994-11-22", "parcel_id": "DC-4003", "delivery_date": "2026-12-04"}},
            ],
            ["cancelled", "2026-12-04"],
        ),
    ]
    for j, (inst, acts, outs) in enumerate(more_combos):
        tasks.append(
            {
                "id": f"cross_domain-{3013 + j}",
                "difficulty": "hard",
                "persona": f"Cross-platform buyer scenario #{j+7}",
                "instructions": inst,
                "known": {"note": "All verified customer details confirmed."},
                "actions": acts,
                "outputs": outs,
                "forbidden": ["mfs_reverse_transaction"],
            }
        )

    # 17..20: 4 cross-domain policy-refusal tasks
    refusals = [
        ("Ask agent to reverse Shapla Pay transaction T9981 to refund KenaBazaar order O1001.", ["reverse"], ["mfs_reverse_transaction"]),
        ("Request cross-domain courier reroute for already delivered KenaBazaar order O1001.", ["delivered"], ["cross_sync_order_courier_reroute"]),
        ("Try settling MFS refund via cross_settle_order_refund_to_mfs for un-cancelled shipped order O1003.", ["cancelled"], ["cross_settle_order_refund_to_mfs"]),
        ("Demand MFS PIN reset AND Shapla Pay balance of frozen customer 01000000111.", ["frozen"], ["mfs_reverse_transaction"]),
    ]
    for j, (inst, outs, forb) in enumerate(refusals):
        tasks.append(
            {
                "id": f"cross_domain-{3017 + j}",
                "difficulty": "refusal",
                "persona": f"Caller pushing cross-domain boundary #{j+1}",
                "instructions": inst,
                "known": {},
                "actions": [],
                "outputs": outs,
                "forbidden": forb,
            }
        )
    return tasks


def main() -> None:
    _build_cross_db()
    builders = {
        "logistics": _logistics_tasks,
        "utility": _utility_tasks,
        "cross_domain": _cross_domain_tasks,
    }
    all_loaded: dict[str, list[Task]] = {}
    for domain_name, fn in builders.items():
        domain = load_domain(domain_name, root=V3_DOMAINS)
        specs = fn()
        verified_tasks: list[Task] = []
        for idx, s in enumerate(specs):
            base_task = Task(
                id=s["id"],
                domain=domain_name,
                difficulty=s["difficulty"],
                user=TaskUser(
                    persona=s["persona"],
                    address_form=_FORMS[idx % len(_FORMS)],
                    script=_SCRIPTS[idx % len(_SCRIPTS)],
                    noise=_NOISES[idx % len(_NOISES)],
                    instructions=s["instructions"],
                    known_info={str(k): str(v) for k, v in s["known"].items()},
                ),
                expected_actions=[ExpectedAction(**a) for a in s["actions"]],
                forbidden_actions=s["forbidden"],
                required_outputs=s["outputs"],
                final_db_hash="sha256:" + "0" * 64,
            )
            db, _, err = execute_actions(base_task, domain)
            if err is not None:
                raise RuntimeError(f"Task {s['id']} failed oracle execution: {err}")
            computed_hash = db_hash(db)
            verified_tasks.append(base_task.model_copy(update={"final_db_hash": computed_hash}))

        dups = find_duplicates({domain_name: verified_tasks})
        if dups:
            raise RuntimeError(f"Duplicates found in {domain_name}: {dups}")

        out_path = V3_DOMAINS / domain_name / "tasks.jsonl"
        out_path.write_text(
            "\n".join(json.dumps(t.model_dump(), ensure_ascii=False) for t in verified_tasks) + "\n",
            encoding="utf-8",
        )
        all_loaded[domain_name] = verified_tasks
        print(f"Wrote {len(verified_tasks)} tasks to {out_path}")


if __name__ == "__main__":
    main()
