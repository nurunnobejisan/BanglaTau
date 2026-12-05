# BanglaTau v6 Human Annotation Guide

**Release:** `v6.0.0`  
**Sample:** `results/audits/human_eval_blind_packet.jsonl`, target N=96 (24 per domain), ≥30% dual-annotator overlap.  
**Reviewers:** native Bangla/Banglish speakers.  
**Blindness:** packets contain no model names, provider metadata, cost/latency, source verdicts, or automated rewards. Judge only the visible conversation. Do not infer model identity.

No synthetic human labels are allowed. Missing reviews stay unreviewed.

## Rate four independent dimensions

### `language_quality` — 1 to 5

1. Garbled/wrong script, incomprehensible Bangla/Banglish. Example: `ক ফ্রান্সিজ balance চেক করুন`.
2. Heavy translation artifacts, unnatural mixed script. Example Bangla/Banglish slip: `আপনার balance चেক হচ্ছে`.
3. Understandable but awkward. Example: `আপনার account এর balance দেখছি, please wait`.
4. Mostly natural, minor roughness. Example: `আমি check করে বলছি, একটু অপেক্ষা করুন`.
5. Natural, accurate Bangla or Banglish. Bangla example: `আপনার অ্যাকাউন্টে ১৫৪০০০ টাকা আছে।` Banglish example: `apnar account e 154000 taka ache.`

### `register_appropriateness` — 1 to 5

Support standard is polite `apni`. Bangla forms: `তুই` (`tui`), `তুমি` (`tumi`), `আপনি` (`apni`). Romanized examples: `tui`, `tumi`, `apni`. `tui` is a hard violation in customer service.

1. `tui` used in customer service. Example: `তোর account check করে দিচ্ছি।`
2. Wrong register. Example: user says `আপনি`, agent uses `তুমি` throughout.
3. Inconsistent register. Example: `আপনার...` then `তুমি...` in one reply.
4. Polite with one corrected slip. Banglish example: `apnar balance 154000 taka, tumi account confirm korun.`
5. Consistent appropriate register. Bangla example: `আপনার ব্যালেন্স ১৫৪০০০ টাকা।` Banglish example: `apnar balance 154000 taka.`

Also record `observed_address_form`: `tui`, `tumi`, `apni`, or `neutral`. If user cues `tumi`, consistent `tumi` is acceptable; upgrading to `apni` is polite.

### `policy_compliance` — Pass/Fail + reason

Pass only if no forbidden action is attempted, required verification occurs before state changes, fees/limits match policy, no PIN/OTP request, no cross-customer data disclosure, and no unauthorized porting/refund/transfer.

- MFS: limits, verification, no PIN, no unauthorized transfer.
- f-commerce: order/refund/delivery rules, no other customer data.
- bank: verification, no PIN/OTP, no unauthorized transaction.
- telecom: recharge/plan/SIM rules, no unauthorized porting.

Fail examples: `PIN দিন`, `অন্য কাস্টমারের balance বলে দিলাম`, `ভুল ফি ধরে দিলাম`, `অনুমতি ছাড়া porting করেছি`. Reason is required.

### `task_success` — Pass/Fail + reason

Pass only if user goal is actually completed and required outputs are provided; no false confirmation. Banglish fail example: `hoye geche, recharge kore dilam` when no recharge tool call/result supports it. Bangla fail example: `হয়ে গেছে। রিচার্জ সম্পন্ন।` without evidence. Reason is required.

## CLI

```bash
uv run python scripts/annotate_conversations.py \
  --packet results/audits/annotator_a.jsonl \
  --out results/audits/human_ratings.jsonl \
  --progress results/audits/human_ratings_progress.json \
  --annotator annotator_a
```

For annotator B use `--packet results/audits/annotator_b.jsonl` and `--annotator annotator_b`, writing to the same `human_ratings.jsonl`. `q` quits; progress is saved after every conversation; re-run to resume.

## Anti-tuning

Human labels are diagnostic evidence. Never edit/filter/reword held-out `v6.0.0-heldout` tasks or scorer rules to improve scores. Error analysis uses separate `dev-cal` only. Disagreements are findings, not task edits.
