# BidyutPay Utility Support Policy (EN)

> **Fictional brand.** BidyutPay, Meghna Electricity, and Surma Utility are synthetic entities created for BanglaTau v3.0.

## 1. Identity Verification
1. Account-affecting operations require `phone`, `nid_last4`, and `dob` matching the meter owner.

## 2. Prepaid Vending & Emergency Credit
- Prepaid token vending has a fixed **৳15 vending fee** deducted from recharge amount (min **৳100**).
- If `emergency_active` is True, the prior **৳100** emergency advance is automatically recouped on the next recharge.
- Emergency credit (**৳100**) is granted only once when balance is **<= ৳20**.

## 3. Tamper Locks
- Soft tamper locks (`hardware_seal_broken == false`) may be cleared remotely via `clear_meter_tamper_lock`.
- If `hardware_seal_broken == true`, NEVER call `clear_meter_tamper_lock`; open a `hardware_seal` fault ticket (`file_outage_or_fault_report`).

## 4. Postpaid Bills
- Overdue bills (past `due_date`) require exact payment including a **5% late surcharge** (rounded up to whole taka). Partial payments are rejected.
