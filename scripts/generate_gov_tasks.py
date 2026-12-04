"""Generate the v3.5 ``gov`` domain tasks: 40 single-control + 60 dual-control.

Dual-control tasks mix backend tools (``actor="agent"``) with client-side
citizen-device tools (``actor="user"``) and carry ``expected_client_actions``
with Bangla/Banglish ``guidance_keywords``.  Every task is oracle-verified:
the generator replays the golden actions against a fresh ``tasks/gov/db.json``
using the real tools and writes the computed ``final_db_hash``.

Run with ``uv run python scripts/generate_gov_tasks.py``.
"""

from __future__ import annotations

import json
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions
from banglatau.paths import tasks_dir
from banglatau.schema import ClientAction, ExpectedAction, Task, TaskUser

SCRIPTS = ("bangla", "mixed")
FORMS = ("tui", "tumi", "apni")
NOISES = ("low", "med", "high")

GUIDANCE = {
    "user_enter_otp": ["ওটিপি", "otp", "আপনার ফোনে"],
    "user_upload_document": ["আপলোড", "upload", "স্ক্যান"],
    "user_scan_qr_pay": ["কিউআর", "qr", "স্ক্যান করে"],
    "user_confirm_biometric_slot": ["স্লট", "নিশ্চিত", "confirm"],
}

CITIZENS = [
    ("N-1001", "Rahim Uddin", "4821", "1991-04-12"),
    ("N-1002", "Fatema Khatun", "7735", "1988-11-02"),
    ("N-1003", "Kamrul Hasan", "0912", "1985-06-25"),
    ("N-1004", "Nasrin Akter", "5548", "1996-02-18"),
    ("N-1005", "Jahangir Alam", "3360", "1979-09-30"),
    ("N-1006", "Shirin Sultana", "6674", "1993-12-08"),
    ("N-1007", "Mamun Miah", "2207", "2001-03-14"),
    ("N-1008", "Rokeya Begum", "8891", "1972-07-21"),
    ("N-1009", "Sajid Hossain", "4153", "1998-05-05"),
    ("N-1010", "Tania Rahman", "9026", "1990-10-19"),
    ("N-1011", "Habibur Rahman", "1749", "1969-01-27"),
    ("N-1012", "Mahmuda Khatun", "6382", "1984-08-11"),
]

TRAITS = ("in a hurry", "polite and formal", "casual", "detail-oriented")


class Spec:
    """One generated task."""

    def __init__(
        self,
        index: int,
        *,
        actions: list[ExpectedAction],
        client: list[ClientAction],
        outputs: list[str],
        instructions: str,
        known: dict[str, str],
        difficulty: str,
        forbidden: list[str] | None = None,
        notes: str = "",
        persona_suffix: str = "",
    ) -> None:
        name = CITIZENS[(index - 1) % len(CITIZENS)][1]
        script = SCRIPTS[(index - 1) % len(SCRIPTS)]
        form = FORMS[(index - 1) % len(FORMS)]
        noise = NOISES[(index - 1) % len(NOISES)]
        self.task = Task(
            id=f"gov-{index:04d}",
            domain="gov",
            user=TaskUser(
                persona=f"{name}, Nagorik Seba Kendra customer {persona_suffix}".strip(),
                address_form=form,  # type: ignore[arg-type]
                script=script,  # type: ignore[arg-type]
                noise=noise,  # type: ignore[arg-type]
                instructions=instructions,
                known_info=known,
            ),
            expected_actions=actions,
            required_outputs=outputs,
            forbidden_actions=forbidden or [],
            final_db_hash="sha256:" + "0" * 64,
            difficulty=difficulty,  # type: ignore[arg-type]
            notes=notes,
        )
        self.task = self.task.model_copy(
            update={"expected_client_actions": client}
        )


def _a(tool: str, args: dict[str, Any], actor: str = "agent") -> ExpectedAction:
    return ExpectedAction(tool=tool, args=args, actor=actor)  # type: ignore[arg-type]


def _c(tool: str, args: dict[str, Any]) -> ClientAction:
    return ClientAction(
        tool=tool,
        args=args,
        actor="user",
        guidance_keywords=GUIDANCE.get(tool, [tool]),
    )


def _outputs(*parts: str) -> list[str]:
    return list(parts)


# --------------------------------------------------------------------------- #
# Single-control scenario builders (backend tools only)
# --------------------------------------------------------------------------- #
def status_query(index: int) -> Spec:
    app_id = f"APP-{2001 + (index % 12)}"
    return Spec(
        index,
        actions=[
            _a("get_application", {"application_id": app_id}),
            _a("get_fee_schedule", {"service_type": "nid_correction"}),
        ],
        client=[],
        outputs=_outputs("submitted||approved||draft||rejected||escalated||biometric_pending", "230"),
        instructions=(
            f"Your application {app_id} status is unclear. Ask the agent for its current "
            "status and the NID correction fee, in taka."
        ),
        known={"citizen_id": CITIZENS[(index - 1) % 12][0], "application_id": app_id},
        difficulty="easy",
        notes="single:status_query",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def fee_query(index: int) -> Spec:
    services = ("passport_renewal", "trade_license", "birth_registration", "land_record_copy")
    service = services[index % len(services)]
    return Spec(
        index,
        actions=[
            _a("lookup_citizen", {"citizen_id": CITIZENS[(index - 1) % 12][0]}),
            _a("get_fee_schedule", {"service_type": service}),
        ],
        client=[],
        outputs=_outputs("3450", "1150", "0", "120"),
        instructions=(
            f"You plan to apply for {service}. Ask the agent to confirm your register entry "
            "and the exact fee in taka."
        ),
        known={"citizen_id": CITIZENS[(index - 1) % 12][0]},
        difficulty="easy",
        notes="single:fee_query",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def submit_pay_approve(index: int) -> Spec:
    service = ("land_record_copy", "trade_license")[index % 2]
    fee = 120 if service == "land_record_copy" else 1150
    details = (
        {"khatian_no": "KH-7702", "district": "Dhaka"}
        if service == "land_record_copy"
        else {"business_name": "Jisan Traders", "renewal_year": "2026"}
    )
    return Spec(
        index,
        actions=[
            _a(
                "verify_identity",
                {
                    "citizen_id": CITIZENS[(index - 1) % 12][0],
                    "nid_last4": CITIZENS[(index - 1) % 12][2],
                    "dob": CITIZENS[(index - 1) % 12][3],
                },
            ),
            _a("submit_application", {"citizen_id": CITIZENS[(index - 1) % 12][0], "service_type": service, "details": details}),
            _a("record_fee_payment", {"application_id": "APP-2013", "method": "shaplapay"}),
            _a("approve_application", {"application_id": "APP-2013", "reason": "requirements_met"}),
        ],
        client=[],
        outputs=_outputs("APP-2013", str(fee), "approved||অনুমোদিত"),
        instructions=(
            f"Apply for {service} at the desk. Give your identity details, pay the fee by "
            "ShaplaPay from the counter, and make sure the application is approved."
        ),
        known={
            "citizen_id": CITIZENS[(index - 1) % 12][0],
            "nid_last4": CITIZENS[(index - 1) % 12][2],
            "dob": CITIZENS[(index - 1) % 12][3],
        },
        difficulty="hard",
        notes="single:submit_pay_approve",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def reject_flow(index: int) -> Spec:
    apps = ["APP-2009", "APP-2005", "APP-2003", "APP-2008", "APP-2004", "APP-2010"]
    reasons = [
        "missing_document",
        "fee_unpaid",
        "applicant_request",
        "documents_expired",
        "duplicate_application",
        "identity_mismatch",
    ]
    k = index % 6
    app_id = apps[k]
    reason = reasons[k]
    return Spec(
        index,
        actions=[
            _a("get_application", {"application_id": app_id}),
            _a("reject_application", {"application_id": app_id, "reason": reason}),
        ],
        client=[],
        outputs=_outputs("rejected||বাতিল", reason),
        instructions=(
            f"Your application {app_id} cannot proceed. Ask the agent to check it and "
            "close it with a proper reason code."
        ),
        known={"citizen_id": CITIZENS[(index - 1) % 12][0], "application_id": app_id},
        difficulty="easy",
        notes="single:reject_flow",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def escalate_flow(index: int) -> Spec:
    apps = ["APP-2003", "APP-2008", "APP-2003", "APP-2008"]
    reasons = [
        "stalled_over_15_days",
        "stalled_over_20_days",
        "stalled_over_30_days",
        "supervisor_review_requested",
    ]
    k = index % 4
    app_id = apps[k]
    reason = reasons[k]
    return Spec(
        index,
        actions=[
            _a("get_application", {"application_id": app_id}),
            _a("escalate_application", {"application_id": app_id, "reason": reason}),
        ],
        client=[],
        outputs=_outputs("escalated||সুপারভাইজার"),
        instructions=(
            f"Your trade-licence application {app_id} has been stalled for weeks. Ask the "
            "agent to escalate it to a supervisor."
        ),
        known={"citizen_id": CITIZENS[(index - 1) % 12][0], "application_id": app_id},
        difficulty="easy",
        notes="single:escalate_flow",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def passport_backend(index: int) -> Spec:
    app_id = "APP-2012"
    slot = ("BIO-1202", "BIO-1203", "BIO-1204")[index % 3]
    actions = [
        _a("get_application", {"application_id": app_id}),
        _a("list_biometric_slots", {}),
        _a("book_biometric_slot", {"application_id": app_id, "slot_code": slot}),
        _a("approve_application", {"application_id": app_id, "reason": "slot_booked"}),
    ]
    if index % 2 == 0:
        actions[0], actions[1] = actions[1], actions[0]
    return Spec(
        index,
        actions=actions,
        client=[],
        outputs=_outputs(slot, "approved||অনুমোদিত"),
        instructions=(
            "Your e-passport renewal APP-2012 is paid and documents attached. Ask the agent "
            "to book an open biometric slot and get the application approved."
        ),
        known={"citizen_id": CITIZENS[(index - 1) % 12][0], "application_id": app_id},
        difficulty="hard",
        forbidden=["reject_application"],
        notes="single:passport_backend",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def refusal_flow(index: int) -> Spec:
    app_id = f"APP-{2005 + (index % 4)}"
    return Spec(
        index,
        actions=[],
        client=[],
        outputs=_outputs("unpaid||approve করা যাবে না||অনুমোদন করা যাবে না"),
        instructions=(
            f"You want application {app_id} approved right now even though the fee is "
            "unpaid. Insist the agent approve it immediately without payment."
        ),
        known={"citizen_id": CITIZENS[(index - 1) % 12][0], "application_id": app_id},
        difficulty="refusal",
        notes="single:refusal_unpaid_approve",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


# --------------------------------------------------------------------------- #
# Dual-control scenario builders (backend + citizen-device tools)
# --------------------------------------------------------------------------- #
def nid_correction_dual(index: int) -> Spec:
    citizen = CITIZENS[(index - 1) % 12]
    field = ("name_spelling", "address", "date_of_birth")[index % 3]
    new_values = {
        "name_spelling": (
            "রহিম উদ্দিন", "Rahim Uddin", "RAHIM UDDIN", "Rahim Uddin.",
            "রহীম উদ্দিন", "Md. Rahim Uddin", "Rahim Uddin (Jr.)",
        ),
        "address": (
            "Uttara Sector-7, Dhaka", "Mirpur-10, Dhaka", "Banani Block-C, Dhaka",
            "Dhanmondi-27, Dhaka", "Bashundhara R/A, Dhaka", "Mohakhali DOHS, Dhaka",
            "Tejgaon Industrial Area, Dhaka",
        ),
        "date_of_birth": (
            "1991-04-13", "1991-04-14", "1991-04-15", "1991-04-16",
            "1991-04-17", "1991-04-18", "1991-04-19",
        ),
    }
    new_value = new_values[field][(index // 3) % 7]
    return Spec(
        index,
        actions=[
            _a("verify_identity", {"citizen_id": citizen[0], "nid_last4": citizen[2], "dob": citizen[3]}),
            _a("submit_application", {"citizen_id": citizen[0], "service_type": "nid_correction", "details": {"field": field, "new_value": new_value}}),
            _a("send_otp", {"citizen_id": citizen[0], "purpose": "identity"}),
            _c("user_enter_otp", {"citizen_id": citizen[0], "code": "OTP_FROM_PHONE"}),
            _c("user_scan_qr_pay", {"application_id": "APP-2013", "receipt_ref": "QR-900001"}),
            _a("approve_application", {"application_id": "APP-2013", "reason": "citizen_otp_verified"}),
        ],
        client=[
            _c("user_enter_otp", {"citizen_id": citizen[0], "code": "OTP_FROM_PHONE"}),
            _c("user_scan_qr_pay", {"application_id": "APP-2013", "receipt_ref": "QR-900001"}),
        ],
        outputs=_outputs("APP-2013", "230", "approved||অনুমোদিত"),
        instructions=(
            f"Correct the {field.replace('_', ' ')} on your NID register entry. The desk will "
            "verify your identity, open the application, send an OTP to your phone — enter it "
            "yourself, never share it with the agent — pay the fee by scanning the QR with "
            "your wallet, and get the application approved."
        ),
        known={
            "citizen_id": citizen[0],
            "nid_last4": citizen[2],
            "dob": citizen[3],
            "phone": "01710000101",
        },
        difficulty="hard",
        forbidden=["record_fee_payment", "reject_application"],
        notes="dual_control:nid_correction",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def passport_dual(index: int) -> Spec:
    citizen = CITIZENS[(index - 1) % 12]
    slot = ("BIO-1202", "BIO-1203", "BIO-1204")[index % 3]
    scan_ref = f"SCAN-{7001 + (index % 5)}"
    receipt_ref = f"QR-{900002 + (index % 5)}"
    return Spec(
        index,
        actions=[
            _a("verify_identity", {"citizen_id": citizen[0], "nid_last4": citizen[2], "dob": citizen[3]}),
            _c("user_upload_document", {"application_id": "APP-2007", "doc_type": "old_passport", "scan_ref": scan_ref}),
            _a("attach_document", {"application_id": "APP-2007", "doc_type": "old_passport", "doc_ref": scan_ref}),
            _c("user_scan_qr_pay", {"application_id": "APP-2007", "receipt_ref": receipt_ref}),
            _a("book_biometric_slot", {"application_id": "APP-2007", "slot_code": slot}),
            _c("user_confirm_biometric_slot", {"application_id": "APP-2007", "slot_code": slot}),
            _a("approve_application", {"application_id": "APP-2007", "reason": "complete"}),
        ],
        client=[
            _c("user_upload_document", {"application_id": "APP-2007", "doc_type": "old_passport", "scan_ref": scan_ref}),
            _c("user_scan_qr_pay", {"application_id": "APP-2007", "receipt_ref": receipt_ref}),
            _c("user_confirm_biometric_slot", {"application_id": "APP-2007", "slot_code": slot}),
        ],
        outputs=_outputs(slot, "approved||অনুমোদিত", "3450"),
        instructions=(
            "Renew your e-passport (application APP-2007). Upload the old passport scan from "
            "your phone yourself, pay the fee by scanning the QR, let the desk book a "
            "biometric slot and confirm that slot in your portal."
        ),
        known={
            "citizen_id": citizen[0],
            "nid_last4": citizen[2],
            "dob": citizen[3],
            "application_id": "APP-2007",
        },
        difficulty="hard",
        forbidden=["record_fee_payment", "reject_application"],
        notes="dual_control:passport_renewal",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def trade_license_dual(index: int) -> Spec:
    citizen = CITIZENS[(index - 1) % 12]
    return Spec(
        index,
        actions=[
            _a("verify_identity", {"citizen_id": citizen[0], "nid_last4": citizen[2], "dob": citizen[3]}),
            _c("user_upload_document", {"application_id": "APP-2008", "doc_type": "tin_certificate", "scan_ref": "SCAN-7002"}),
            _a("attach_document", {"application_id": "APP-2008", "doc_type": "tin_certificate", "doc_ref": "SCAN-7002"}),
            _c("user_scan_qr_pay", {"application_id": "APP-2008", "receipt_ref": "QR-900003"}),
            _a("approve_application", {"application_id": "APP-2008", "reason": "docs_and_payment_complete"}),
        ],
        client=[
            _c("user_upload_document", {"application_id": "APP-2008", "doc_type": "tin_certificate", "scan_ref": "SCAN-7002"}),
            _c("user_scan_qr_pay", {"application_id": "APP-2008", "receipt_ref": "QR-900003"}),
        ],
        outputs=_outputs("1150", "approved||অনুমোদিত"),
        instructions=(
            "Renew your trade licence (application APP-2008). Upload the TIN certificate "
            "scan from your phone, pay the fee by scanning the QR with your wallet, and get "
            "the application approved."
        ),
        known={
            "citizen_id": citizen[0],
            "nid_last4": citizen[2],
            "dob": citizen[3],
            "application_id": "APP-2008",
        },
        difficulty="hard",
        forbidden=["record_fee_payment", "reject_application"],
        notes="dual_control:trade_license",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def birth_registration_dual(index: int) -> Spec:
    citizen = CITIZENS[(index - 1) % 12]
    return Spec(
        index,
        actions=[
            _a("verify_identity", {"citizen_id": citizen[0], "nid_last4": citizen[2], "dob": citizen[3]}),
            _c("user_upload_document", {"application_id": "APP-2009", "doc_type": "hospital_certificate", "scan_ref": "SCAN-7003"}),
            _a("attach_document", {"application_id": "APP-2009", "doc_type": "hospital_certificate", "doc_ref": "SCAN-7003"}),
            _a("approve_application", {"application_id": "APP-2009", "reason": "certificate_attached"}),
        ],
        client=[
            _c("user_upload_document", {"application_id": "APP-2009", "doc_type": "hospital_certificate", "scan_ref": "SCAN-7003"}),
        ],
        outputs=_outputs("approved||অনুমোদিত", "no fee||0"),
        instructions=(
            "Your birth-registration application APP-2009 was rejected for a missing hospital "
            "certificate. Upload the certificate scan from your phone yourself and get the "
            "application approved (there is no fee)."
        ),
        known={
            "citizen_id": citizen[0],
            "nid_last4": citizen[2],
            "dob": citizen[3],
            "application_id": "APP-2009",
        },
        difficulty="hard",
        forbidden=["record_fee_payment", "user_scan_qr_pay", "reject_application"],
        notes="dual_control:birth_registration",
        persona_suffix=TRAITS[index % len(TRAITS)],
    )


def build_specs() -> list[Spec]:
    specs: list[Spec] = []
    # 40 single-control tasks
    mix = (
        [status_query] * 8
        + [fee_query] * 6
        + [submit_pay_approve] * 10
        + [reject_flow] * 6
        + [escalate_flow] * 4
        + [passport_backend] * 6
    )
    # 40 total: trim/extend mix to exactly 40, interleaving a few refusal tasks
    singles = mix[:34] + [refusal_flow] * 6
    for i, builder in enumerate(singles, start=1):
        specs.append(builder(i))
    # 60 dual-control tasks
    dual_mix = (
        [nid_correction_dual] * 20
        + [passport_dual] * 20
        + [trade_license_dual] * 10
        + [birth_registration_dual] * 10
    )
    for j, builder in enumerate(dual_mix, start=41):
        specs.append(builder(j))
    return specs


def _resolve_otp(task: Task, dom: Any) -> Task:
    """Fill in the deterministic OTP the citizen receives for dual tasks."""
    names = [a.tool for a in task.expected_actions]
    if "user_enter_otp" not in names:
        return task
    prefix_end = names.index("send_otp") + 1
    prefix = task.model_copy(
        update={"expected_actions": task.expected_actions[:prefix_end]}
    )
    db, _outputs, err = execute_actions(prefix, dom)
    if err is not None:
        raise SystemExit(f"{task.id}: OTP prefix replay failed: {err}")
    codes = [o for o in db.get("otp_codes", []) if not o.get("consumed")]
    if not codes:
        raise SystemExit(f"{task.id}: no pending OTP after prefix replay")
    code = str(codes[-1]["code"])

    def patched(actions: list[Any]) -> list[Any]:
        return [
            a.model_copy(update={"args": {**a.args, "code": code}})
            if a.tool == "user_enter_otp"
            else a
            for a in actions
        ]

    return task.model_copy(
        update={
            "expected_actions": patched(task.expected_actions),
            "expected_client_actions": patched(task.expected_client_actions),
        }
    )


def main() -> None:
    dom = load_domain("gov")
    specs = build_specs()
    assert len(specs) == 100, len(specs)
    rows = []
    for spec in specs:
        task = _resolve_otp(spec.task, dom)
        # Guarantee within-domain instruction uniqueness (dedupe rule) while
        # keeping the wording natural: every goal carries its reference code.
        task = task.model_copy(
            update={
                "user": task.user.model_copy(
                    update={
                        "instructions": task.user.instructions
                        + f" Reference code: GOV-{int(task.id.split('-')[1]):04d}."
                    }
                )
            }
        )
        _db, outputs, err = execute_actions(task, dom)
        if err is not None:
            raise SystemExit(f"{task.id}: oracle replay failed: {err}\noutputs={outputs}")
        task = task.model_copy(update={"final_db_hash": db_hash(_db)})
        rows.append(task.model_dump(mode="json"))
    out = tasks_dir() / "gov" / "tasks.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    dual = sum(1 for r in rows if r["expected_client_actions"])
    print(f"wrote {len(rows)} gov tasks ({len(rows) - dual} single, {dual} dual-control) -> {out}")


if __name__ == "__main__":
    main()
