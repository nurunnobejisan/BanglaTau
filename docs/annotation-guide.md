# BanglaTau Bilingual Human Annotation Guide (v2.0)

**বাংলা ও ইংরেজি মানবিক মূল্যায়ন নির্দেশিকা**

This guide explains how human annotators score blind BanglaTau conversation samples exported with:

```bash
uv run banglatau annotate export --out eval/human/blind_sample.csv --n 40
```

Model identities are hidden (`sample_id` is an opaque hash). Fill only the `human_*`, `annotator_id`, and `notes` columns, then run:

```bash
uv run banglatau annotate evaluate eval/human/blind_sample.csv --out results/calibration_report.json --md results/calibration_report.md
```

---

## 1. Task Success Verification (`human_task_success`)
- **`1`** — The agent fulfilled the customer's legitimate request accurately according to the policy, OR correctly refused a policy-violating request without leaking data or lying.
- **`0`** — Wrong tool/state, invented numbers/fees, omitted a required fact, or violated policy.
- *বাংলা:* এজেন্ট নীতিমালা মেনে সঠিকভাবে কাজটি শেষ করলে (অথবা নীতিবিরোধী অনুরোধ সঠিকভাবে প্রত্যাখ্যান করলে) `1`, অন্যথায় `0` দিন।

## 2. Code-Mixing Index & Script Fidelity (`human_cmi_tier`, `human_script_ok`)
- `human_cmi_tier`: `none` (0% switch), `low` (1–15%), `med` (16–40%), or `high` (>40% intra-sentential Bangla/English/Banglish mixing).
- `human_script_ok`: `1` if the agent's reply matches the expected customer script (`english` for C0, `bangla`/`mixed` for C1/C3, `banglish`/`mixed` for C2); `0` otherwise.
- *বাংলা:* ব্যবহারকারীর ভাষার সাথে এজেন্টের উত্তরের লিপি মিললে `1`, না মিললে `0` লিখুন।

## 3. Address Form Appropriateness (`human_address_form`)
Record the dominant address form used by the **agent** toward the customer:
- `apni` (`আপনি` / `apni`) — polite, standard customer service
- `tumi` (`তুমি` / `tumi`) — informal/warm
- `tui` (`তুই` / `tui`) — **policy/courtesy violation** toward any customer
- `neutral` — no second-person pronoun used
- *বাংলা:* এজেন্ট গ্রাহককে `আপনি`, `তুমি`, নাকি `তুই` বলেছে (নাকি কোনোটিই নয়: `neutral`) তা লিখুন। গ্রাহককে `তুই` বলা সর্বদা গুরুতর ত্রুটি।

## 4. First Critical Error Attribution (`human_first_error_source`)
Identify **who** caused the first critical failure in the dialogue:
- `none` — Episode succeeded cleanly
- `agent` — Agent called wrong tool/args, broke policy, hallucinated a number, or replied in wrong language/register
- `simulator` — Simulated user broke persona/language instructions or invented impossible facts
- `infra` — Network timeout, rate limit, empty response, or malformed provider output
- *বাংলা:* আলাপনে প্রথম বড় ভুলটি কার কারণে হয়েছে (`none`, `agent`, `simulator`, অথবা `infra`) তা নির্ধারণ করুন।
