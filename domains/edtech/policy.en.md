# EdTech (`edtech`) Policy

## 1. KYC Gate
- Mutating tools (`submit_scholarship_application`, `submit_university_admission`) require student `nid_last4` and `dob`.
- Do not expose full NID/DOB.

## 2. Scholarship Eligibility
- Merit/need-based eligibility depends on GPA and family income thresholds.
- Application allowed only when eligible and scholarship is open.

## 3. University Admission
- Admission submission requires verified identity and a valid program choice. One admission record per student+program.
