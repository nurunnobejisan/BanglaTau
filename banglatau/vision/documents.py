"""Synthetic multimodal document/receipt helpers (v70-75).

Generates deterministic text artifacts for receipts, utility bills, and prescriptions.
No real-world brand names.
"""

from __future__ import annotations

from typing import Any


def render_receipt_text(*, provider: str, tx_id: str, amount_bdt: int, sender: str, receiver: str, date: str) -> str:
    return (
        f"{provider} Receipt\n"
        f"Transaction ID: {tx_id}\n"
        f"Date: {date}\n"
        f"From: {sender}\n"
        f"To: {receiver}\n"
        f"Amount: {amount_bdt} BDT\n"
        "Status: Successful\n"
    )


def render_utility_bill_text(*, provider: str, account_no: str, month: str, amount_bdt: int, due_date: str) -> str:
    return (
        f"{provider} Utility Bill\n"
        f"Account: {account_no}\n"
        f"Month: {month}\n"
        f"Amount Due: {amount_bdt} BDT\n"
        f"Due Date: {due_date}\n"
    )


def render_prescription_text(*, clinic: str, patient: str, drug: str, dosage: str, date: str) -> str:
    return (
        f"{clinic} Prescription\n"
        f"Date: {date}\n"
        f"Patient: {patient}\n"
        f"Drug: {drug}\n"
        f"Dosage: {dosage}\n"
    )


def extract_amount_bdt(text: str) -> int | None:
    # Prefer an amount explicitly marked with BDT.
    tokens = text.replace("\n", " ").split()
    for i, tok in enumerate(tokens):
        cleaned = tok.replace(",", "").strip()
        if cleaned.isdigit() and i + 1 < len(tokens) and tokens[i + 1].strip().upper() == "BDT":
            return int(cleaned)
    for tok in tokens:
        cleaned = tok.replace(",", "").strip()
        if cleaned.isdigit():
            val = int(cleaned)
            if 10 <= val <= 10_000_000:
                return val
    return None


def document_metadata(kind: str, fields: dict[str, Any]) -> dict[str, Any]:
    return {"kind": kind, "fields": dict(fields)}
