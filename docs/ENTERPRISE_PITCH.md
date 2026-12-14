# BanglaTau — Enterprise AI Evaluation & Localization Suite

> **Live Observatory:** `https://bangla-tau-seo-3114.vercel.app`  
> **Interactive Custom Data Demo:** `https://bangla-tau-seo-3114.vercel.app/demo`

## Why BanglaTau for Enterprise?
Bangladeshi customers in **MFS, Banking, F-commerce, and Telecom** do not speak textbook Bangla—they mix Bangla, English, and Banglish (`tk`, `koto`, `bhai`), switch between **আপনি / তুমি / তুই**, and use regional dialects. Standard English benchmarks miss these failures completely.

## What We Deliver
1. **Executable Policy-Bound Benchmark (192 Core Tasks × C0–C3):**
   - Scores agents on **final database state** (`pass@1`, `pass@4`, `pass^4`), not just prose.
   - Enforces strict domain guardrails (e.g., never asking for PIN/OTP, KYC before account actions, exact `৳` fee arithmetic).
2. **Regional Dialect & Realism Engine:**
   - Supports **Chittagonian, Sylheti, Noakhali, Barishal, and Rajshahi** lexical profiles (`banglatau/realism/dialects.py`).
3. **Human-in-the-Loop & Judge Calibration:**
   - Turnkey 3-annotator Bengali validation pipeline (`eval/human/prepare_and_merge_reviews.py`) with Cohen's $\kappa$, Fleiss' $\kappa$, and Krippendorff's $\alpha$.
4. **Live Custom Data Tester (`/demo`):**
   - Upload your own `.jsonl` / `.csv` / `.txt` customer transcripts and test policy compliance + register fidelity in real time.

## Pilot Engagement
- **Week 1:** Run your current support bot/LLM on BanglaTau (`C0–C3`) and deliver a baseline `pass^4` & failure-taxonomy report.
- **Week 2–3:** Fine-tune (SFT + DPO) on decontaminated domain data (`train/configs/`).
- **Week 4:** Re-evaluate, calibrate with native Bengali reviewers, and deploy behind production guardrails.
