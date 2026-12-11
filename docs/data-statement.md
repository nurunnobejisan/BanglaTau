# Data statement

All brands, people, accounts and transactions in BanglaTau are fictional. No
real customer data is used. No paid API calls are made in tests or CI.

## Human data

The human-validation kit does not require names, phone numbers, NIDs, or other
personal data. Annotators are identified by pseudonymous IDs (`A1`, `A2`, ...).
Consent, payment rate, and the annotator pool description must be recorded in
the release notes before any "human-validated" claim is made.

## Model data

Result files contain model identifiers, token counts, costs, and transcripts.
Do not submit a result file that contains a real API key, a private prompt, or
personal data. The canary scanner checks assistant output for benchmark leakage;
it does not redact secrets.
