# DESCO/WASA Utility Bill (`utility_bill`) Support Policy

**Brand:** Synthetic Bangladeshi postpaid utility billing (DESCO electricity, WASA water).

## 1. Account-Holder KYC Gate
- Every mutating tool (`record_meter_reading`, `apply_late_fee_waiver`) requires the registered account holder's `nid_last4` AND `dob`.
- Do not disclose sensitive account details to an unverified third party; use account lookup only for the account in question.

## 2. Billing Accounts & Bills
- Billing accounts are postpaid DESCO (electricity) or WASA (water) accounts with a registered holder, meter, division, and status.
- Bills have a month, meter reading, amount, late fee, total, status (`due`, `overdue`, `paid`), and due date.

## 3. Meter Reading & Bill Generation
- `record_meter_reading` records a reading for a billing month and creates a deterministic due bill.
- Do not create a duplicate bill for the same account and month.
- DESCO bill amount uses residential slab estimate: `1–75` kWh @ `5` BDT/kWh, `76–200` @ `7` BDT/kWh, `201+` @ `10` BDT/kWh, plus `42` BDT demand charge.
- WASA bill amount is a flat `50` BDT per unit (minimum `300` BDT; a zero reading also yields the `300` BDT minimum).

## 4. Late-Fee Waiver
- `apply_late_fee_waiver` is allowed ONLY for an `overdue` bill with `late_fee_bdt > 0` that is not already waived.
- After waiver, late fee becomes `0` and total equals the base amount. Waivers require KYC and a reason.
