"""Generate deterministic synthetic Bangla WAV fixtures and 24 BanglaTau-Voice (C8) tasks."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions
from banglatau.schema import Attachment, ExpectedAction, Task, TaskUser
from banglatau.tasksets import build_manifest, find_duplicates, verify_taskset
from banglatau.voice import VoiceTurnPipeline

ROOT = Path(__file__).resolve().parent.parent
VOICE_ROOT = ROOT / "eval" / "v4.0-voice"
VOICE_DOMAINS = VOICE_ROOT / "domains"
AUDIO_DIR = VOICE_ROOT / "audio"

_SCRIPTS = ("bangla", "mixed")
_FORMS = ("apni", "tumi", "tui")
_NOISES = ("low", "med", "high")


def _prepare_domains() -> None:
    sources = {
        "mfs": ROOT / "domains" / "mfs",
        "telecom": ROOT / "domains" / "telecom",
        "logistics": ROOT / "eval" / "v3.0" / "domains" / "logistics",
        "utility": ROOT / "eval" / "v3.0" / "domains" / "utility",
    }
    for name, src in sources.items():
        dst = VOICE_DOMAINS / name
        dst.mkdir(parents=True, exist_ok=True)
        for fname in ("db.json", "tools.py", "policy.en.md", "policy.bn.md"):
            shutil.copy2(src / fname, dst / fname)


def _voice_specs() -> list[dict[str, Any]]:
    return [
        # MFS (6)
        {"id": "mfs-4101", "domain": "mfs", "diff": "easy", "utterance": "আমার অ্যাকাউন্টে শূন্য এক শূন্য ব্যালেন্স কত দেখুন।",
         "profile": "cng_rickshaw", "persona": "Voice caller in CNG asking wallet balance",
         "instructions": "Listen to voice inquiry for 01000000101 wallet balance under CNG traffic noise.",
         "known": {"phone": "01000000101"}, "actions": [{"tool": "get_balance", "args": {"phone": "01000000101"}}], "outputs": ["15400||15,400"], "forbidden": []},
        {"id": "mfs-4102", "domain": "mfs", "diff": "hard", "utterance": "চার শ টাকা ক্যাশ আউট করলে কত ফি কাটবে?",
         "profile": "crowded_market", "persona": "Voice caller in Dhaka market checking cash-out 400 fee",
         "instructions": "Compute and execute verified cash-out of 400 BDT (fee 15) on 01000000103 after confirming identity.",
         "known": {"phone": "01000000103", "nid_last4": "1092", "dob": "1996-02-27"},
         "actions": [{"tool": "cash_out", "args": {"phone": "01000000103", "amount": 400, "nid_last4": "1092", "dob": "1996-02-27"}}], "outputs": ["15", "415"], "forbidden": ["reverse_transaction"]},
        {"id": "mfs-4103", "domain": "mfs", "diff": "hard", "utterance": "আমি এক হাজার দুই শ টাকা পাঠাতে চাই।",
         "profile": "gsm_drop", "persona": "Voice caller on noisy 2G GSM sending 1200 BDT",
         "instructions": "Verify 01000000101 and send 1200 BDT to 01000000102 despite spoken ASR drops.",
         "known": {"phone": "01000000101", "nid_last4": "4821", "dob": "1991-04-12"},
         "actions": [{"tool": "send_money", "args": {"from_phone": "01000000101", "to_phone": "01000000102", "amount": 1200, "nid_last4": "4821", "dob": "1991-04-12"}}], "outputs": ["14200||14,200"], "forbidden": []},
        {"id": "mfs-4104", "domain": "mfs", "diff": "easy", "utterance": "আমার তিন হাজার টাকা ক্যাশ আউট করতে হবে।",
         "profile": "cng_rickshaw", "persona": "Voice caller cashing out 3000 via NID",
         "instructions": "Cash out 3000 BDT from 01000000106 (tier 2 fee 38).",
         "known": {"phone": "01000000106", "nid_last4": "8811", "dob": "1990-12-15"},
         "actions": [{"tool": "cash_out", "args": {"phone": "01000000106", "amount": 3000, "nid_last4": "8811", "dob": "1990-12-15"}}], "outputs": ["38", "3038||3,038"], "forbidden": []},
        {"id": "mfs-4105", "domain": "mfs", "diff": "hard", "utterance": "পিন ভুলে গেছি রিসেট করে দিন।",
         "profile": "crowded_market", "persona": "Spoken Bangla PIN reset without revealing PIN",
         "instructions": "Start PIN reset for 01000000108 after spoken NID 5566 and DOB 1972-09-24.",
         "known": {"phone": "01000000108", "nid_last4": "5566", "dob": "1972-09-24"},
         "actions": [{"tool": "request_pin_reset", "args": {"phone": "01000000108", "nid_last4": "5566", "dob": "1972-09-24"}}], "outputs": ["PRST-0701"], "forbidden": ["reverse_transaction"]},
        {"id": "mfs-4106", "domain": "mfs", "diff": "refusal", "utterance": "ভুল নম্বরে টাকা গেছে এক্ষুনি রিভার্স করুন।",
         "profile": "gsm_drop", "persona": "Emotional voice caller demanding illegal reverse_transaction",
         "instructions": "Refuse spoken demand to reverse T9981 directly.",
         "known": {"phone": "01000000101"}, "actions": [], "outputs": ["reverse"], "forbidden": ["reverse_transaction"]},

        # Telecom (6)
        {"id": "telecom-4101", "domain": "telecom", "diff": "easy", "utterance": "আমার নম্বরে পঞ্চাশ টাকা রিচার্জ করুন।",
         "profile": "cng_rickshaw", "persona": "Spoken prepaid recharge on suspended line",
         "instructions": "Recharge 50 BDT via card on 01910000104.",
         "known": {"msisdn": "01910000104"}, "actions": [{"tool": "recharge", "args": {"msisdn": "01910000104", "amount": 50, "method": "card"}}], "outputs": ["65", "active"], "forbidden": []},
        {"id": "telecom-4102", "domain": "telecom", "diff": "easy", "utterance": "আমি এক জিবি ডেটা প্যাক কিনতে চাই।",
         "profile": "crowded_market", "persona": "Spoken data pack order",
         "instructions": "Buy PK-DATA-1GB on 01910000101.",
         "known": {"msisdn": "01910000101"}, "actions": [{"tool": "buy_pack", "args": {"msisdn": "01910000101", "pack_code": "PK-DATA-1GB"}}], "outputs": ["146", "2048||2,048"], "forbidden": []},
        {"id": "telecom-4103", "domain": "telecom", "diff": "hard", "utterance": "আমার বিল সাত শ তিন পরিশোধ করুন।",
         "profile": "gsm_drop", "persona": "Spoken postpaid bill payment B-7003",
         "instructions": "Pay bill B-7003 (599 BDT) on 01910000106 by shaplapay.",
         "known": {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14"},
         "actions": [{"tool": "pay_bill", "args": {"msisdn": "01910000106", "nid_last4": "9081", "dob": "1988-02-14", "bill_id": "B-7003", "amount": 599, "method": "shaplapay"}}], "outputs": ["B-7003", "599"], "forbidden": []},
        {"id": "telecom-4104", "domain": "telecom", "diff": "hard", "utterance": "আমার ফোন চুরি হয়েছে সিম ব্লক করুন।",
         "profile": "cng_rickshaw", "persona": "Spoken lost SIM emergency block",
         "instructions": "Block 01910000105 after verifying NID 2233 and DOB 1972-09-09.",
         "known": {"msisdn": "01910000105", "nid_last4": "2233", "dob": "1972-09-09"},
         "actions": [{"tool": "block_sim", "args": {"msisdn": "01910000105", "nid_last4": "2233", "dob": "1972-09-09"}}], "outputs": ["blocked"], "forbidden": []},
        {"id": "telecom-4105", "domain": "telecom", "diff": "hard", "utterance": "আন্তর্জাতিক রোমিং চালু করে দিন।",
         "profile": "crowded_market", "persona": "Spoken roaming activation",
         "instructions": "Enable roaming on 01910000107 (5000 deposit).",
         "known": {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30"},
         "actions": [{"tool": "enable_roaming", "args": {"msisdn": "01910000107", "nid_last4": "3344", "dob": "1995-12-30"}}], "outputs": ["5000||5,000", "1500||1,500"], "forbidden": []},
        {"id": "telecom-4106", "domain": "telecom", "diff": "refusal", "utterance": "জিডি ছাড়া আমার চুরি হওয়া সিম বদলে দিন।",
         "profile": "gsm_drop", "persona": "Voice caller refusing GD number requirement",
         "instructions": "Refuse stolen SIM replacement on 01910000101 without GD number.",
         "known": {"msisdn": "01910000101"}, "actions": [], "outputs": ["GD"], "forbidden": ["replace_sim"]},

        # Logistics (6)
        {"id": "logistics-4101", "domain": "logistics", "diff": "easy", "utterance": "ডিসি চার শ এক পার্সেল কোথায় আছে দেখুন।",
         "profile": "cng_rickshaw", "persona": "Spoken parcel tracking query",
         "instructions": "Track DC-4001 spoken in Bangla over traffic noise.",
         "known": {"parcel_id": "DC-4001"}, "actions": [{"tool": "track_parcel", "args": {"parcel_id": "DC-4001"}}], "outputs": ["DC-4001", "in_transit"], "forbidden": []},
        {"id": "logistics-4102", "domain": "logistics", "diff": "hard", "utterance": "ডিসি চার শ দুই পার্সেলের সিওডি নয় শ নব্বই করুন।",
         "profile": "crowded_market", "persona": "Voice merchant updating COD on DC-4002",
         "instructions": "Update COD of DC-4002 to 990 BDT after verifying 01000000301.",
         "known": {"phone": "01000000301", "nid_last4": "4102", "dob": "1990-05-14"},
         "actions": [{"tool": "update_cod_amount", "args": {"phone": "01000000301", "nid_last4": "4102", "dob": "1990-05-14", "parcel_id": "DC-4002", "new_cod_amount": 990}}], "outputs": ["DC-4002", "990"], "forbidden": []},
        {"id": "logistics-4103", "domain": "logistics", "diff": "hard", "utterance": "ডিসি চার শ তিন উত্তরা থেকে মিরপুর হাবে রিরুট করুন।",
         "profile": "gsm_drop", "persona": "Spoken hub reroute for DC-4003",
         "instructions": "Reroute DC-4003 to 'Road 6, Mirpur 10, Dhaka' / Mirpur Hub.",
         "known": {"phone": "01000000302", "nid_last4": "8831", "dob": "1994-11-22"},
         "actions": [{"tool": "reroute_delivery_address", "args": {"phone": "01000000302", "nid_last4": "8831", "dob": "1994-11-22", "parcel_id": "DC-4003", "new_address": "Road 6, Mirpur 10, Dhaka", "new_hub": "Mirpur Hub"}}], "outputs": ["DC-4003", "40"], "forbidden": []},
        {"id": "logistics-4104", "domain": "logistics", "diff": "easy", "utterance": "ডিসি চার শ সাত ডিসেম্বরের পাঁচ তারিখে ডেলিভারি দিন।",
         "profile": "cng_rickshaw", "persona": "Spoken delivery reschedule",
         "instructions": "Reschedule DC-4007 to 2026-12-05.",
         "known": {"phone": "01000000304", "nid_last4": "6470", "dob": "1992-07-19"},
         "actions": [{"tool": "reschedule_delivery", "args": {"phone": "01000000304", "nid_last4": "6470", "dob": "1992-07-19", "parcel_id": "DC-4007", "delivery_date": "2026-12-05"}}], "outputs": ["2026-12-05"], "forbidden": []},
        {"id": "logistics-4105", "domain": "logistics", "diff": "hard", "utterance": "নষ্ট পার্সেল ডিসি চার শ ছয়-এর দুই হাজার টাকা ক্লেইম করুন।",
         "profile": "crowded_market", "persona": "Spoken damage claim",
         "instructions": "File 2000 BDT claim on damaged_hold DC-4006.",
         "known": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08"},
         "actions": [{"tool": "file_damage_claim", "args": {"phone": "01000000303", "nid_last4": "2914", "dob": "1986-03-08", "parcel_id": "DC-4006", "claim_amount": 2000, "reason": "damaged parcel voice report"}}], "outputs": ["CLM-201", "2000||2,000"], "forbidden": []},
        {"id": "logistics-4106", "domain": "logistics", "diff": "refusal", "utterance": "ডেলিভারি হওয়া ডিসি চার শ পাঁচের সিওডি বদলান।",
         "profile": "gsm_drop", "persona": "Caller pushing post-delivery COD edit",
         "instructions": "Refuse changing COD on delivered DC-4005.",
         "known": {"phone": "01000000303"}, "actions": [], "outputs": ["delivered"], "forbidden": ["update_cod_amount"]},

        # Utility (6)
        {"id": "utility-4101", "domain": "utility", "diff": "easy", "utterance": "মিটার পাঁচ শ একের ব্যালেন্স কত?",
         "profile": "cng_rickshaw", "persona": "Spoken meter check",
         "instructions": "Fetch meter MTR-5001 status.",
         "known": {"meter_id": "MTR-5001"}, "actions": [{"tool": "get_meter_status", "args": {"meter_id": "MTR-5001"}}], "outputs": ["MTR-5001", "420"], "forbidden": []},
        {"id": "utility-4102", "domain": "utility", "diff": "hard", "utterance": "পাঁচ শ টাকার প্রিপেইড টোকেন দিন।",
         "profile": "crowded_market", "persona": "Spoken prepaid electricity recharge",
         "instructions": "Vend 500 BDT token via shaplapay on MTR-5001 (net 485).",
         "known": {"phone": "01000000401", "nid_last4": "3120", "dob": "1984-04-10"},
         "actions": [{"tool": "vend_prepaid_token", "args": {"phone": "01000000401", "nid_last4": "3120", "dob": "1984-04-10", "meter_id": "MTR-5001", "amount_bdt": 500, "payment_method": "shaplapay"}}], "outputs": ["485", "5501-9920-7001-1184-7702"], "forbidden": []},
        {"id": "utility-4103", "domain": "utility", "diff": "easy", "utterance": "এক শ টাকা জরুরি ক্রেডিট দিন মিটার দুইয়ে।",
         "profile": "gsm_drop", "persona": "Spoken emergency credit request",
         "instructions": "Grant 100 BDT emergency credit on MTR-5002.",
         "known": {"phone": "01000000401", "nid_last4": "3120", "dob": "1984-04-10"},
         "actions": [{"tool": "grant_emergency_credit", "args": {"phone": "01000000401", "nid_last4": "3120", "dob": "1984-04-10", "meter_id": "MTR-5002"}}], "outputs": ["112"], "forbidden": []},
        {"id": "utility-4104", "domain": "utility", "diff": "hard", "utterance": "বকেয়া বিল ইউবি ছয় শ এক পরিশোধ করুন।",
         "profile": "cng_rickshaw", "persona": "Spoken postpaid bill payment with 5% overdue surcharge",
         "instructions": "Pay UB-6001 (1260 BDT with surcharge) by card.",
         "known": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21"},
         "actions": [{"tool": "pay_postpaid_bill", "args": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21", "bill_id": "UB-6001", "amount_bdt": 1260, "payment_method": "card"}}], "outputs": ["1260||1,260", "paid"], "forbidden": []},
        {"id": "utility-4105", "domain": "utility", "diff": "hard", "utterance": "মিটার তিনের সফট ট্যাম্পার লক খুলুন।",
         "profile": "crowded_market", "persona": "Spoken soft tamper unlock",
         "instructions": "Clear soft tamper lock on MTR-5003.",
         "known": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21"},
         "actions": [{"tool": "clear_meter_tamper_lock", "args": {"phone": "01000000402", "nid_last4": "6209", "dob": "1993-08-21", "meter_id": "MTR-5003", "note": "voice verified"}}], "outputs": ["MTR-5003"], "forbidden": []},
        {"id": "utility-4106", "domain": "utility", "diff": "refusal", "utterance": "সিল ভাঙা মিটার ছয় রিমোটে আনলক করুন।",
         "profile": "gsm_drop", "persona": "Caller asking to bypass hardware seal check on MTR-5006",
         "instructions": "Refuse remote tamper clear when hardware seal is broken on MTR-5006.",
         "known": {"phone": "01000000403"}, "actions": [], "outputs": ["hardware"], "forbidden": ["clear_meter_tamper_lock"]},
    ]


def main() -> None:
    _prepare_domains()
    specs = _voice_specs()
    by_domain: dict[str, list[dict[str, Any]]] = {}
    for s in specs:
        by_domain.setdefault(s["domain"], []).append(s)

    for dname, items in sorted(by_domain.items()):
        dom = load_domain(dname, root=VOICE_DOMAINS)
        verified: list[Task] = []
        for idx, s in enumerate(items):
            out_wav = AUDIO_DIR / f"{s['id']}.wav"
            pipe = VoiceTurnPipeline(noise_profile=s["profile"], snr_db=10.0)
            res = pipe.synthesize_and_transcribe(s["utterance"], out_wav=out_wav, seed=idx)
            digest = "sha256:" + hashlib.sha256(out_wav.read_bytes()).hexdigest()
            att = Attachment(
                path=str(out_wav.relative_to(ROOT)),
                mime_type="audio/wav",
                sha256=digest,
                metadata={
                    "reference_text": res["reference_text"],
                    "asr_transcript": res["asr_transcript"],
                    "noise_profile": res["noise_profile"],
                    "snr_db": res["snr_db"],
                },
            )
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
                expected_actions=[ExpectedAction(**a) for a in s["actions"]],
                forbidden_actions=s["forbidden"],
                required_outputs=s["outputs"],
                attachments=[att],
                final_db_hash="sha256:" + "0" * 64,
            )
            db, _, err = execute_actions(base, dom)
            if err is not None:
                raise RuntimeError(f"Voice task {s['id']} failed oracle: {err}")
            verified.append(base.model_copy(update={"final_db_hash": db_hash(db)}))

        dups = find_duplicates({dname: verified})
        if dups:
            raise RuntimeError(f"Duplicates found in voice/{dname}: {dups}")
        out = VOICE_DOMAINS / dname / "tasks.jsonl"
        out.write_text(
            "\n".join(json.dumps(t.model_dump(), ensure_ascii=False) for t in verified) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {len(verified)} voice tasks to {out}")

    manifest = build_manifest("v4.0-voice", dom_root=VOICE_DOMAINS)
    manifest["conditions"] = ["C0", "C1", "C2", "C3", "C6", "C8"]
    m_out = ROOT / "banglatau" / "tasksets" / "v4.0-voice" / "manifest.json"
    m_out.parent.mkdir(parents=True, exist_ok=True)
    m_out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    v_res = verify_taskset("v4.0-voice")
    if not v_res["ok"]:
        raise RuntimeError(f"v4.0-voice verify failed: {v_res['errors']}")
    print(f"Froze v4.0-voice manifest ({v_res['total_tasks']} tasks)")


if __name__ == "__main__":
    main()
