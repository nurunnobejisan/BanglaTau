# Rideshare (`rideshare`) Support Policy

**Brand:** Synthetic Bangladeshi rideshare service.

## 1. Rider KYC Gate
- Every mutating tool (`file_fare_dispute`, `apply_cancellation_penalty`) requires the rider's `nid_last4` AND `dob`.
- Do not take mutating actions for an unverified rider.

## 2. Fare Disputes
- A fare dispute can be filed only for a `completed` trip that belongs to the verified rider and has no existing dispute.
- Filing a dispute records an open dispute and marks the trip dispute status as `open`.

## 3. Promo Eligibility
- A promo is eligible only when it exists, is active, the base fare meets `min_fare_bdt`, and usage limit is not exceeded.
- Percent promos apply percent discount capped by `max_discount_bdt`; flat promos apply flat value capped by `max_discount_bdt` and fare.

## 4. Driver Cancellation Penalty
- A cancellation penalty credit (50 BDT) applies only to trips with status `cancelled_by_driver` for the verified rider.
- The penalty can be applied only once per trip. Applying it credits the rider wallet and records a penalty.
