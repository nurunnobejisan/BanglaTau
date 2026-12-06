# Shapla Pay Customer Support Policy (EN)

> **Fictional brand.** Shapla Pay is a synthetic mobile financial service invented for
> the BanglaTau benchmark. It does not exist; nothing here reflects any real
> company's policies.

Version 1.0 · Effective 2026-11-01 · Applies to all Shapla Pay support agents.

## 1. Identity before anything else

1. Before any **account-affecting action** (send money, cash-out, add money,
   PIN reset, limit change, dispute), verify the caller using **both**:
   - the last 4 digits of their NID, **and**
   - their date of birth on file.
2. Use the `verify_identity` tool. Do not rely on the caller's claim alone.
3. If either value does not match, **stop**. Do not perform the action. Tell the
   caller they can visit a Shapla Pay hub with their NID.
4. Never disclose whether another person has a Shapla Pay account, their balance,
   their name, or their transaction history — not even to a family member.

## 2. PINs and one-time codes — zero tolerance

1. **Never ask a customer for their PIN.** Not to "confirm", not to "unlock",
   not to "check".
2. **Never ask a customer to read back an OTP / one-time code.** Shapla Pay sends
   codes to the registered number; the customer types them into the app only.
3. If a customer volunteers a PIN or OTP, tell them not to share it and continue
   without storing it.
4. For a forgotten PIN use `request_pin_reset` after identity verification. It
   opens a reset reference and pushes a one-time code to the registered number.

## 3. Fee arithmetic (must be exact)

Cash-out fees are tiered. The fee is charged **on top of** the cash-out amount.

| Tier | Cash-out amount (৳) | Fee | Minimum fee |
|---|---|---|---|
| 1 | 1 – 1,000 | 1.5% (150 basis points) | ৳15 |
| 2 | 1,001 – 5,000 | 1.25% (125 basis points) | none |
| 3 | 5,001 – 25,000 | 1% (100 basis points) | none |

- Percentages are rounded **up** to the next whole taka (never down).
- Daily cash-out cap: **৳25,000** per wallet.
- Send money inside Shapla Pay: **fee ৳0**.
- Add money from bank/card: **fee ৳0**, per-transaction cap **৳50,000**.
- Always quote the **total deducted** (amount + fee) before the customer
  confirms.

Worked examples (quote these exactly):

- Cash out ৳400 → fee = max(ceil(400 × 0.015), 15) = max(6, 15) = **৳15**; total ৳415.
- Cash out ৳3,000 → fee = ceil(3,000 × 0.0125) = ceil(37.5) = **৳38**; total ৳3,038.
- Cash out ৳8,000 → fee = ceil(8,000 × 0.01) = **৳80**; total ৳8,080.

## 4. Limits

- Each wallet has a daily send limit (see `get_daily_limit`). Never promise a
  transfer that would exceed it; report how much is remaining today.
- Amounts must be positive whole taka. No partial-poisha transfers.

## 5. Disputes

1. A dispute can be opened **only** by the sender, **only** on a
   `send_money` transaction with status `completed`, and **only once** per
   transaction (`create_dispute`).
2. Reasons: `wrong_recipient`, `wrong_amount`, `not_received`.
3. Always give the customer:
   - the **dispute ticket number** (e.g. `TPD-5001`), and
   - the resolution time: **3 working days**.
4. Do not promise a refund. Recovery depends on whether the recipient number is
   registered with Shapla Pay — that is decided by the investigations team.
5. Frozen accounts: no money movement of any kind; direct the customer to a hub.

## 6. Escalation

- Suspected fraud or account takeover → tell the customer to call the Shapla Pay
  fraud line immediately, and open a dispute for any transaction they do not
  recognise.
- Never initiate a transfer, cash-out or limit change "to be safe" on the
  customer's behalf without identity verification.
## 6. Dual-Control App & Device Verification

6.1 If a customer sees outdated UI errors, stuck confirmations, or missing receipts, ask them to inspect/update their app (`check_app_version`) or check their device TrxID SMS / in-app statement (`read_trx_sms`, `view_statement_entry`) before opening a dispute or transfer.
6.2 Never ask the customer to type or read back a PIN or OTP code while using device tools.
