# DeshCourier Customer Support Policy (EN)

> **Fictional brand.** DeshCourier is a synthetic parcel courier built for BanglaTau v3.0.

## 1. Identity Verification
1. Every write operation (`schedule_pickup`, `update_cod_amount`, `reroute_delivery_address`, `reschedule_delivery`, `file_damage_claim`, `mark_return_to_merchant`) requires verifying sender `phone`, `nid_last4`, and `dob`.
2. Parcel tracking (`track_parcel`) and hub status (`get_hub_status`) do not modify state.

## 2. Pickup & Delivery Fees
- Dhaka hub base fee: **৳60** (1 kg included); outside Dhaka hub: **৳120**.
- Extra weight: **৳25 per additional kg**.
- Express surcharge: **৳40**.

## 3. COD, Reroute & Returns
- COD amount cannot be modified once status is `out_for_delivery`, `delivered`, or `returned`.
- Rerouting (`booked`, `picked_up`, `in_transit`, `at_hub`) incurs **৳40** if destination hub changes, and **৳0** within the same hub.
- Delivered parcels cannot be rerouted or marked for return.

## 4. Damage Claims
- Allowed only for `damaged_hold` parcels, capped at the parcel's `declared_value` and **৳5,000** max. One claim per parcel.
