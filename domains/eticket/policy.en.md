# eTicket (`eticket`) Support Policy

**Brand:** Synthetic Bangladeshi bus/train/launch e-ticketing service.

## 1. Passenger KYC Gate
- Every mutating tool (`change_seat`, `request_refund`) requires the passenger's `nid_last4` AND `dob`.
- Do not take mutating actions for an unverified passenger or for a booking that does not belong to the passenger.

## 2. Bookings & Availability
- Bookings are for bus/train/launch trips with a seat, fare, status, and refund window.
- Seat availability is determined by the trip's booked seats.

## 3. Seat Changes
- Seat changes are allowed only for `confirmed` bookings.
- The new seat must exist on the same trip and be available; the new seat cannot be the same as the current seat.
- A successful seat change updates the booking seat and the trip's booked seat list.

## 4. Refunds
- Refunds are allowed only for `confirmed` bookings within the refundable window (`today <= refundable_until`) and when `refund_percent > 0`.
- Refund amount is `paid_bdt * refund_percent / 100` (deterministic).
- A successful refund marks the booking as `refunded`, records the refund, and releases the seat.
