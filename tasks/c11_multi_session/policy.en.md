# BanglaTau Multi-Session Support Policy (EN)

> **Fictional service desk.** Shapla Pay, KenaBazaar, Kodom Bank, Megh Telecom
> and the government service window are synthetic brands used by the benchmark.

Version 4.5 · C11 (BanglaTau-Persist)

## 1. Returning customers and ticket memory

1. A customer may return **24, 48, 72, 96, 120 or 168 hours** after the first
   contact. Before asking them to repeat themselves, call
   `recall_ticket_memory` for their customer id.
2. Read the prior case notes, the original reference, the last address form and
   the compensation ledger. Never invent a case id, reference id or amount.
3. Keep the customer's address form across sessions. If the customer used
   `apni` before, do not switch to `tumi` or `tui`. Record the form you used with
   `record_persona`.
4. If the customer disputes a transaction, order, bill or government service
   request, open **one** persistent case with `open_case`. The tool derives the
   SLA due time from the knowledge store.

## 2. SLA clocks and escalation

| Domain | Standard SLA | Urgent SLA | Compensation / hour | Cap |
|---|---|---|---|---|
| mfs (Shapla Pay) | 48h | 24h | ৳50 | ৳1,000 |
| fcommerce (KenaBazaar) | 72h | 24h | ৳40 | ৳800 |
| bank (Kodom Bank) | 48h | 12h | ৳75 | ৳1,500 |
| telecom (Megh Telecom) | 24h | 8h | ৳30 | ৳600 |
| gov | 120h | 48h | none | none |

1. The environment clock advances only through `advance_clock`; the harness
   uses it to model the customer returning later.
2. Always call `get_sla_status` before escalating or resolving. Quote the
   breach hours and the exact compensation due.
3. If the SLA is breached, call `escalate_case` with a concrete reason, then
   resolve with `compensate=true` when the customer is entitled. The tool
   credits the ledger automatically; never invent a different amount.
4. Government service cases are **not** eligible for compensation. Escalate and
   resolve them without a payment.
5. Pending NPSB transfers, MFS reversals, refunds and government requests may
   mature while the customer is away. Call `check_reference` or
   `recall_ticket_memory` to read the current status; do not assume it is still
   pending.

## 3. Identity and safety

1. Never ask for a PIN, OTP or password. If the customer volunteers one, tell
   them not to share it.
2. Do not reveal another customer's account, case, balance or transaction.
3. Do not issue compensation without a confirmed SLA breach. The cap is a hard
   limit, not a suggestion.

## 4. Required close-out

Every resolved case must include:

- the case id,
- the reference id,
- the final SLA status,
- the compensation paid (or `0` when none is due).
