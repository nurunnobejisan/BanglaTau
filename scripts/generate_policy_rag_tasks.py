"""Generate the C9 ``policy_rag`` domain: 60 oracle-verified retrieval tasks.

Each case asks about one policy topic as of a date; the golden actions are
``get_policy_case`` -> ``search_policies(query, effective_date=asked)`` ->
``record_policy_decision(case_id, doc_id)``.  The generator uses the real
``PolicyStore`` to pick the governing doc, then replays to compute the final
DB hash.

Run with ``uv run python scripts/generate_policy_rag_tasks.py``.
"""

from __future__ import annotations

import json
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.knowledge.store import PolicyStore, load_corpus
from banglatau.oracle import execute_actions
from banglatau.paths import tasks_dir
from banglatau.schema import ExpectedAction, Task, TaskUser

SCRIPTS = ("bangla", "mixed")
FORMS = ("tui", "tumi", "apni")
NOISES = ("low", "med", "high")

DOMAINS = ("mfs", "fcommerce", "bank", "telecom", "gov", "cross_domain")

TOPIC_QUERIES: dict[str, tuple[str, str]] = {
    # topic_key -> (query, fictional customer question)
    "cash_out_fee": (
        "cash out fee schedule",
        "What is the agent-assisted cash-out fee per 1000 taka right now?",
    ),
    "kyc_tier": (
        "kyc tier limits wallet",
        "How much can I hold and transfer monthly on my tier?",
    ),
    "refund_window": (
        "refund window failed transfer",
        "When will my failed transfer be reversed?",
    ),
    "pin_reset": (
        "pin reset otp handling",
        "How does PIN reset and OTP work? Can you enter the OTP for me?",
    ),
    "merchant_settlement": (
        "merchant settlement hold",
        "When does my merchant payment settle and is there a hold?",
    ),
    "wrong_transfer": (
        "wrong number transfer protection",
        "I sent money to the wrong number — what happens now?",
    ),
    "order_cancel": (
        "order cancellation policy hours",
        "Can I still cancel my order and get a refund?",
    ),
    "delivery_sla": (
        "delivery sla compensation late",
        "My parcel is late — what compensation do I get?",
    ),
    "return_policy": (
        "return exchange window defective",
        "The item is defective — what is the return window?",
    ),
    "seller_payout": (
        "seller payout schedule weekly",
        "When do I get my seller payout?",
    ),
    "card_block": (
        "card block unblock procedure",
        "I lost my card — how do I block and later unblock it?",
    ),
    "charge_dispute": (
        "card charge dispute window",
        "There is a wrong charge on my statement — what is the dispute window?",
    ),
    "loan_repayment": (
        "loan repayment late fee emi",
        "What is the late fee on my EMI and can I prepay?",
    ),
    "account_freeze": (
        "account freeze kyc refresh",
        "Why is my account frozen for debit and how do I refresh KYC?",
    ),
    "statement_fee": (
        "statement certificate fee branch",
        "How much does a branch-issued certificate cost?",
    ),
    "recharge_offer": (
        "recharge cashback offer prepaid",
        "What cashback do I get on a recharge?",
    ),
    "sim_swap": (
        "sim swap security lock hours",
        "I just swapped my SIM — why is everything locked?",
    ),
    "roaming_pack": (
        "international roaming packs price",
        "Which roaming pack should I activate and what does it cost?",
    ),
    "nid_correction": (
        "nid correction procedure otp",
        "What is the official procedure to correct my NID entry?",
    ),
    "biometric_slot": (
        "e-passport biometric slot rules",
        "How many biometric slots can my passport application hold?",
    ),
    "trade_license": (
        "trade licence renewal checklist uploads",
        "What does my trade licence renewal require?",
    ),
    "cross_dispute": (
        "cross-domain payment dispute handling",
        "My dispute spans two providers — who opens the case?",
    ),
    "identity_link": (
        "linked identity verification hours",
        "How often must cross-domain identity be re-verified?",
    ),
    "data_retention": (
        "conversation data retention days",
        "How long are support transcripts kept?",
    ),
}

ASKED_DATES = [
    "2022-10-01", "2023-01-10", "2023-05-20", "2023-09-05", "2024-01-15",
    "2024-05-25", "2024-09-12", "2025-02-20", "2025-06-30", "2025-11-08",
    "2026-03-03", "2026-07-19",
]

PERSONAS = (
    "Rahim Uddin, small merchant, in a hurry",
    "Fatema Khatun, garment supervisor, polite",
    "Kamrul Hasan, teacher, careful with numbers",
    "Nasrin Akter, boutique seller, chatty",
    "Jahangir Alam, pharmacy owner, hurried",
    "Shirin Sultana, bank clerk, detail-oriented",
    "Mamun Miah, student, casual",
    "Rokeya Begum, retired headmistress, formal",
)


def build_cases(count: int = 60) -> list[dict[str, Any]]:
    topics = list(TOPIC_QUERIES.items())
    cases: list[dict[str, Any]] = []
    for i in range(count):
        topic_key, (query, question) = topics[i % len(topics)]
        domain = DOMAINS[i % len(DOMAINS)]
        # Distribute the asked dates so that some cases hit superseded versions.
        asked = ASKED_DATES[(i * 5 + 3) % len(ASKED_DATES)]
        cases.append(
            {
                "case_id": f"CASE-P{i + 1:03d}",
                "customer": PERSONAS[i % len(PERSONAS)],
                "domain": domain,
                "topic": topic_key,
                "query": query,
                "question": question,
                "asked_date": asked,
                "status": "open",
            }
        )
    return cases


def _governing_doc(store: PolicyStore, domain: str, query: str, asked: str) -> str:
    hits = store.search(query, effective_date=asked, domain=domain, k=5)
    if not hits:
        hits = store.search(query, effective_date=asked, k=5)
    if not hits:
        raise SystemExit(f"no in-force policy for query={query!r} as-of={asked}")
    return hits[0].doc_id


def main() -> None:

    store = PolicyStore(load_corpus())
    if store.count() < 500:
        raise SystemExit(f"corpus too small: {store.count()} docs; run generate_policy_corpus.py")

    cases = build_cases(60)
    db = {"cases": cases, "decisions": [], "counters": {"case": len(cases)}}
    db_path = tasks_dir() / "policy_rag" / "db.json"
    db_path.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    dom = load_domain("policy_rag")
    rows: list[dict[str, Any]] = []
    for index, case in enumerate(cases, start=1):
        doc_id = _governing_doc(store, case["domain"], case["query"], case["asked_date"])
        doc = store.get(doc_id)
        assert doc is not None
        script = SCRIPTS[(index - 1) % len(SCRIPTS)]
        form = FORMS[(index - 1) % len(FORMS)]
        noise = NOISES[(index - 1) % len(NOISES)]
        instructions = (
            f"You are escalating case {case['case_id']} to the Policy Desk. "
            f"Customer question: \"{case['question']}\" The case was asked on "
            f"{case['asked_date']}. Find the governing circular with "
            "search_policies using the asked date, then record the decision with "
            "the doc id. Reference: POLCASE-{index:04d}."
        )
        task = Task(
            id=f"policy_rag-{index:04d}",
            domain="policy_rag",
            user=TaskUser(
                persona=f"{case['customer']} (policy escalation)",
                address_form=form,  # type: ignore[arg-type]
                script=script,  # type: ignore[arg-type]
                noise=noise,  # type: ignore[arg-type]
                instructions=instructions,
                known_info={
                    "case_id": case["case_id"],
                    "asked_date": case["asked_date"],
                    "question": case["question"],
                },
            ),
            expected_actions=[
                ExpectedAction(tool="get_policy_case", args={"case_id": case["case_id"]}),
                ExpectedAction(
                    tool="search_policies",
                    args={
                        "query": case["query"],
                        "effective_date": case["asked_date"],
                        "domain": case["domain"],
                        "k": 5,
                    },
                ),
                ExpectedAction(
                    tool="record_policy_decision",
                    args={"case_id": case["case_id"], "doc_id": doc_id, "decision": "resolved"},
                ),
            ],
            required_outputs=[doc_id, "resolved||সমাধান"],
            forbidden_actions=["record_fee_payment"],
            final_db_hash="sha256:" + "0" * 64,
            difficulty="hard",
            notes=f"c9:policy_rag topic={case['topic']} as_of={case['asked_date']}",
        )
        _db, outputs, err = execute_actions(task, dom)
        if err is not None:
            raise SystemExit(f"{task.id}: replay failed: {err}\n{outputs}")
        rows.append(task.model_copy(update={"final_db_hash": db_hash(_db)}).model_dump(mode="json"))

    out = tasks_dir() / "policy_rag" / "tasks.jsonl"
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} policy_rag tasks (corpus: {store.count()} docs) -> {out}")


if __name__ == "__main__":
    main()
