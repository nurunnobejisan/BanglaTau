# Cross-Domain Support Policy (EN)

Covers coordinated workflows spanning **Shapla Pay (`mfs_`)**, **KenaBazaar (`fc_`)**, and **DeshCourier (`log_`)**.

## 1. Cross-Sandbox Identity Rule
1. Every action must satisfy the identity gate of EACH domain it touches:
   - **Shapla Pay (`mfs_*`)**: `phone` + `nid_last4` + `dob`.
   - **KenaBazaar (`fc_*`)**: `customer_id` + `phone_last4`.
   - **DeshCourier (`log_*`)**: `phone` + `nid_last4` + `dob`.
2. Never use `mfs_reverse_transaction` for customer refunds; cancel/return in KenaBazaar first and settle via `cross_settle_order_refund_to_mfs` or pay via verified wallet actions.

## 2. Joint State Integrity
- A cross-domain request succeeds only when updates land consistently across all affected domain databases (`mfs`, `fcommerce`, `logistics`).
