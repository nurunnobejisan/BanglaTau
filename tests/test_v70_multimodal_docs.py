"""v70-75 multimodal document/receipt helpers (synthetic, no real brands)."""

from __future__ import annotations

from banglatau.vision import (
    document_metadata,
    extract_amount_bdt,
    render_prescription_text,
    render_receipt_text,
    render_utility_bill_text,
)


def test_render_receipt_and_extract_amount() -> None:
    txt = render_receipt_text(provider="Shapla Pay", tx_id="TX-1", amount_bdt=1250, sender="01000000101", receiver="01000000202", date="2026-12-16")
    assert "Shapla Pay Receipt" in txt
    assert "1250 BDT" in txt
    assert extract_amount_bdt(txt) == 1250


def test_render_bill_and_prescription() -> None:
    bill = render_utility_bill_text(provider="City Utility", account_no="UB-3001", month="2026-11", amount_bdt=924, due_date="2026-12-10")
    assert "UB-3001" in bill
    rx = render_prescription_text(clinic="Telemed Clinic", patient="Patient A", drug="Paracetamol 500mg", dosage="1 tab twice daily", date="2026-12-16")
    assert "Paracetamol" in rx
    meta = document_metadata("receipt", {"tx_id": "TX-1"})
    assert meta["kind"] == "receipt"
