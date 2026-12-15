# Weather Index Insurance (`weather_index_insurance`) Policy

## 1. Farmer KYC Gate
- Mutating tool `file_weather_claim` requires farmer `nid_last4` and `dob`.

## 2. Weather-Index Claim Rules
- Policy must be active and belong to the verified farmer.
- Event type must match the policy covered event.
- Claim is approved only when `observed_index >= trigger_index`; otherwise rejected with 0 payout.
- One approved/paid claim per policy; duplicates refused.

## 3. Privacy
- Do not expose unneeded PII; verify identity before mutation.
