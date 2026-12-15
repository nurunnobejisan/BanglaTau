# Gov Services (`gov_services`) Policy

## 1. KYC Gate
- Mutating tools (`schedule_nid_appointment`, `schedule_passport_appointment`) require citizen `nid_last4` and `dob`.
- Never expose full NID/DOB.

## 2. Appointment Rules
- Only available slots can be booked. Slot is removed after booking.
- NID and passport appointments use separate slot pools.

## 3. Application Status
- Status lookups are read-only and must be for the identified citizen context.
