"""Generate the C9 policy corpus: 540 effective-dated policy documents.

Six domains × 9 topics × 10 dated versions, with later versions superseding
earlier ones.  Deterministic; run ``uv run python scripts/generate_policy_corpus.py``.
"""

from __future__ import annotations

import json

from banglatau.paths import tasks_dir

DOMAINS = ("mfs", "fcommerce", "bank", "telecom", "gov", "cross_domain")

# topic_key -> (title_template, body_template with {date} placeholders)
TOPICS: dict[str, tuple[str, str]] = {
    "cash_out_fee": (
        "Cash-out fee schedule {ver}",
        "Cash-out fee is {fee} taka per 1000 taka for agent-assisted cash-out and "
        "0 taka for ATM cash-out below {atm_limit} taka. Applies to all Shapla Pay "
        "personal wallets. This circular {verb} on {date} and remains valid until "
        "superseded. Customer support must quote the fee before confirming.",
    ),
    "kyc_tier": (
        "KYC tier limits {ver}",
        "Tier {tier} wallets may hold up to {hold} taka and transfer up to {tx} taka "
        "per month. Upgrading requires NID and a selfie match. Support agents must "
        "verify the tier before promising a transfer. Circular {verb} {date}.",
    ),
    "refund_window": (
        "Refund window for failed transfers {ver}",
        "A failed transfer is auto-reversed within {hours} hours. If the money does "
        "not return within the window, the customer may file a dispute with the "
        "transaction reference. Support must not promise instant reversal. "
        "Effective {date}.",
    ),
    "pin_reset": (
        "PIN reset and OTP handling {ver}",
        "PIN reset requires an OTP sent to the registered number. The customer enters "
        "the OTP on their own device; agents must never ask for or repeat the OTP. "
        "After {attempts} failed attempts the wallet locks for {lock} hours. "
        "Circular {verb} {date}.",
    ),
    "merchant_settlement": (
        "Merchant settlement T+{t} {ver}",
        "Merchant payments settle on a T+{t} basis. Settlement holds of up to "
        "{hold} hours apply to new merchants under 90 days. Support must quote the "
        "hold window when merchants ask about missing funds. Effective {date}.",
    ),
    "wrong_transfer": (
        "Wrong-number transfer protection {ver}",
        "Transfers to a wrong number can be reversed only with the recipient's "
        "consent or a fraud finding. The agent opens a dispute, never promises "
        "recovery, and shares the reference. Limit: {window} hours from the "
        "transaction. Circular {verb} {date}.",
    ),
    "order_cancel": (
        "Order cancellation policy {ver}",
        "Customers may cancel within {hours} hours of ordering if the order is not "
        "shipped. After shipping, only the seller may cancel. Refunds return to the "
        "original payment method within {days} days. Effective {date}.",
    ),
    "delivery_sla": (
        "Delivery SLA and compensation {ver}",
        "Inside Dhaka delivery SLA is {dhaka} hours; outside Dhaka {outside} hours. "
        "Late delivery beyond the SLA earns {comp} taka store credit. Support must "
        "check the SLA clock before promising compensation. Circular {verb} {date}.",
    ),
    "return_policy": (
        "Return and exchange window {ver}",
        "Returns are accepted within {days} days for defective items with photos. "
        "Size exchanges are free once per order. Refunds are issued after the "
        "warehouse scan. Effective {date}.",
    ),
    "seller_payout": (
        "Seller payout schedule {ver}",
        "Seller payouts run weekly on {day} for delivered orders older than "
        "{days} days. Payout holds apply to sellers with refund rates above "
        "{rate} percent. Circular {verb} {date}.",
    ),
    "card_block": (
        "Card block and unblock procedure {ver}",
        "A lost card must be blocked immediately over the phone; unblocking "
        "requires branch visit or in-app verification. Temporary blocks release "
        "after {hours} hours. Agents must verify identity first. Effective {date}.",
    ),
    "charge_dispute": (
        "Card charge dispute window {ver}",
        "Disputes on card charges must be filed within {days} days of the "
        "statement. Provisional credit of {pct} percent may apply after "
        "investigation opens. Support logs the dispute reference. Effective {date}.",
    ),
    "loan_repayment": (
        "Loan repayment and late fee {ver}",
        "EMI is due on the {day}th of each month; late fee is {fee} taka per week "
        "capped at {cap} taka. Prepayment is fee-free after {months} EMIs. "
        "Circular {verb} {date}.",
    ),
    "account_freeze": (
        "Account freeze and KYC refresh {ver}",
        "Accounts with expired KYC are frozen for debit after {days} days of "
        "notice. Credit remains open. Refresh requires branch visit with NID. "
        "Effective {date}.",
    ),
    "statement_fee": (
        "Statement and certificate fees {ver}",
        "Digital statements are free; branch-issued certificates cost {fee} taka "
        "and take {days} working days. Urgent same-day issue costs double. "
        "Circular {verb} {date}.",
    ),
    "recharge_offer": (
        "Recharge cashback offer {ver}",
        "Recharges above {min} taka earn {pct} percent cashback up to {cap} taka "
        "per month. Offer valid for prepaid numbers. Support quotes the cap "
        "before promising cashback. Effective {date}.",
    ),
    "sim_swap": (
        "SIM swap security lock {ver}",
        "A SIM swap triggers a {hours}-hour financial lock on all linked "
        "services. The customer must re-verify with NID last-4 and date of birth "
        "to lift the lock early at a branch. Circular {verb} {date}.",
    ),
    "roaming_pack": (
        "International roaming packs {ver}",
        "Roaming packs start at {price} taka for {days} days with {data} GB. "
        "Auto-renewal is off by default. Support must confirm the pack code "
        "before activation. Effective {date}.",
    ),
    "nid_correction": (
        "NID correction procedure {ver}",
        "Corrections to name spelling, date of birth or address require verified "
        "identity and a citizen-entered OTP. The citizen pays the fee by QR or at "
        "the counter. Corrections never proceed without OTP verification. "
        "Circular {verb} {date}.",
    ),
    "biometric_slot": (
        "e-passport biometric slot rules {ver}",
        "Each application may hold one biometric slot. Slots release automatically "
        "after {days} days of no-show. The citizen confirms the slot in their own "
        "portal before approval. Effective {date}.",
    ),
    "trade_license": (
        "Trade licence renewal checklist {ver}",
        "Renewal requires shop photo and TIN certificate uploads by the citizen, "
        "payment of {fee} taka, and a verified identity. Applications stall if "
        "uploads come from the agent side. Circular {verb} {date}.",
    ),
    "cross_dispute": (
        "Cross-domain payment dispute handling {ver}",
        "For disputes spanning two providers, the receiving provider opens the "
        "case and references the originating transaction. Both providers share "
        "the linked identifier; never ask the customer to relodge elsewhere. "
        "Effective {date}.",
    ),
    "identity_link": (
        "Linked identity verification {ver}",
        "Cross-domain actions verify identity once per episode with NID last-4 "
        "and date of birth, then reuse the verification. Re-verification is "
        "required after {hours} hours. Circular {verb} {date}.",
    ),
    "data_retention": (
        "Conversation data retention {ver}",
        "Support transcripts are retained {days} days for dispute investigation. "
        "Agents must not paste card numbers or OTPs into transcripts. Requests "
        "for early deletion go to the DPO. Effective {date}.",
    ),
}

TOPIC_KEYS = {
    "mfs": ("cash_out_fee", "kyc_tier", "refund_window", "pin_reset", "merchant_settlement", "wrong_transfer", "data_retention", "identity_link"),
    "fcommerce": ("order_cancel", "delivery_sla", "return_policy", "seller_payout", "refund_window", "data_retention"),
    "bank": ("card_block", "charge_dispute", "loan_repayment", "account_freeze", "statement_fee", "identity_link"),
    "telecom": ("recharge_offer", "sim_swap", "roaming_pack", "identity_link", "data_retention"),
    "gov": ("nid_correction", "biometric_slot", "trade_license", "identity_link"),
    "cross_domain": ("cross_dispute", "identity_link", "data_retention"),
}

DATES = [
    "2022-08-01", "2022-12-15", "2023-02-01", "2023-06-15", "2023-11-01",
    "2024-03-10", "2024-07-22", "2024-11-20", "2025-01-05", "2025-05-18",
    "2025-09-30", "2026-02-14", "2026-06-01", "2026-08-15", "2026-10-01",
    "2026-11-10",
]

FEE_VALUES = (15, 16, 17, 18, 18.5, 19)
HOURS_VALUES = (24, 48, 72)


def _value(seed: int, options: tuple) -> object:
    return options[seed % len(options)]


def main() -> None:
    rows: list[dict[str, object]] = []
    number = 0
    for domain in DOMAINS:
        for topic_index, topic_key in enumerate(TOPIC_KEYS[domain]):
            title_template, body_template = TOPICS[topic_key]
            for version, date in enumerate(DATES, start=1):
                number += 1
                seed = version + topic_index * 3 + len(domain)
                fee = _value(seed, FEE_VALUES)
                hours = _value(seed + 1, HOURS_VALUES)
                verb = "takes effect" if version == 1 else "supersedes the previous version with effect from"
                params: dict[str, object] = {
                    "ver": f"v{version}",
                    "fee": fee,
                    "hours": hours,
                    "date": date,
                    "verb": verb,
                    "tier": (version % 3) + 1,
                    "hold": hours * 1000,
                    "tx": 25000 + version * 5000,
                    "atm_limit": 25000,
                    "attempts": 3,
                    "lock": hours,
                    "t": (version % 3) + 1,
                    "window": hours,
                    "days": (version % 7) + 1,
                    "dhaka": hours,
                    "outside": hours + 24,
                    "comp": 100 * ((version % 5) + 1),
                    "day": ("Sunday", "Tuesday", "Wednesday")[version % 3],
                    "rate": (version % 5) + 1,
                    "pct": (version % 40) + 10,
                    "cap": 500 * ((version % 4) + 1),
                    "months": (version % 6) + 1,
                    "min": 100 * ((version % 5) + 1),
                    "data": (version % 5) + 1,
                    "price": 99 * ((version % 9) + 1),
                }
                title = title_template.format(**params)
                body = body_template.format(**params)
                rows.append(
                    {
                        "doc_id": f"POL-{domain}-{topic_index:02d}v{version:02d}",
                        "title": title,
                        "text": body,
                        "domain": domain,
                        "effective_date": date,
                        "source": "policy_rag",
                        "tags": [f"series:{domain}-{topic_index:02d}", topic_key, domain],
                    }
                )
    out = tasks_dir() / "policy_rag" / "knowledge.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} policy docs -> {out}")


if __name__ == "__main__":
    main()
