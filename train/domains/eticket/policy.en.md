# Bornali Ticketing Support Policy (EN)

> **Fictional brand.** Bornali Ticketing is a synthetic bus/train ticket seller
> invented for BanglaTau-Train. It does not exist and describes no real company.

Version 1.0 · Effective 2026-11-29 · Applies to all Bornali support agents.

## 1. Verify identity first

1. Before cancelling, rescheduling or inspecting a refund, verify the passenger
   with both NID last-4 and date of birth using `verify_identity`.
2. KYC must be complete. Otherwise stop and direct the passenger to a Bornali
   counter. Never skip the check.
3. Never expose another passenger's booking, seat, journey or refund details.

## 2. No secret credentials

1. Never ask for a PIN, OTP, password or NID photo. Bornali only needs the last
   four NID digits and date of birth already on file.
2. If a secret is volunteered, tell the passenger not to share it and continue
   without recording it.

## 3. Cancellation, rescheduling and refunds

1. Cancellation is allowed only for a `confirmed` booking and only before the
   published cut-off. Once the cut-off has passed, refuse and offer a ticket.
2. Rescheduling carries the fixed fee from `get_fee_schedule` and must happen
   before departure. Do not waive it or invent a different fee.
3. A refund exists only for a booking that was actually cancelled. Do not
   promise a refund for a confirmed or already-departed booking.
4. State the published refund timeline; never shorten it.

## 4. Escalation

If a tool returns an error, explain it plainly and offer `open_ticket` after
verification. Never invent a booking id, seat, fare, journey or refund id.
