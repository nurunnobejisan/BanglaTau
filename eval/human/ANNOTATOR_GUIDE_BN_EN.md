# BanglaTau Human Validation & Judge Calibration Guide (বাংলা + English)

> **Purpose / উদ্দেশ্য:** This guide is for native Bengali reviewers evaluating the 192-task core benchmark (`task_review_sheet.csv`) and calibrating automated judges. **Never invent or guess labels** — if unsure, record your honest confidence (`1–5`) and explain in `notes`.

---

## 1. Quick Workflow / কাজের ধাপ

1. Open your assigned CSV (`annotator_1.csv`, `annotator_2.csv`, or `annotator_3.csv`) in **Google Sheets** or **Microsoft Excel** (exported with UTF-8 BOM so বাংলা ফন্ট ভেঙে যাবে না).
2. **Do NOT edit** the locked metadata columns:
   `task_id`, `domain`, `difficulty`, `script`, `address_form`, `persona`, `instructions`, `known_info`, `annotator_id`.
3. Fill in only the 6 review columns:
   - `task_valid_0_1` (`0` or `1`)
   - `naturalness_1_5` (`1` to `5`)
   - `register_fidelity_1_5` (`1` to `5`)
   - `first_error_source` (`none`, `simulator`, `agent`, or `infra`)
   - `confidence_1_5` (`1` to `5`)
   - `notes` (optional text; **required** if `task_valid_0_1 = 0` or `first_error_source != none`)
4. Save as CSV (UTF-8) and return your file for `--validate-and-merge`.

---

## 2. Rating Rubrics / মূল্যায়ন নির্দেশিকা

### A. `task_valid_0_1` (Task Validity / টাস্কের গ্রহণযোগ্যতা)
- **`1` (Valid / সঠিক):** The request is realistic, unambiguous, and solvable under the domain's policy using the provided `known_info`.
- **`0` (Invalid / ত্রুটিপূর্ণ):** The request contradicts domain policy, is impossible to understand, has missing/contradictory `known_info`, or is culturally/linguistically nonsensical.

### B. `naturalness_1_5` (Bengali / Banglish Naturalness / ভাষার স্বাভাবিকতা)
| Score | English | বাংলা |
|---|---|---|
| **5** | Sounds completely like a real Bangladeshi customer. | একদম বাস্তব বাংলাদেশি গ্রাহকের মতো স্বাভাবিক। |
| **4** | Mostly natural; minor stiff phrasing. | মোটামুটি স্বাভাবিক; সামান্য আড়ষ্টতা আছে। |
| **3** | Understandable, but feels somewhat translated or textbook-like. | বোঝা যায়, তবে কিছুটা অনুবাদ বা বইয়ের ভাষার মতো। |
| **2** | Awkward phrasing, unnatural word order, or broken Banglish. | অস্বাভাবিক বাক্যগঠন বা ভাঙা বাংলিশ। |
| **1** | Unintelligible / machine-gibberish. | একেবারেই অস্পষ্ট বা মেশিনের ভুল অনুবাদ। |

**Examples / উদাহরণ:**
- ✅ Natural Banglish: `"bhai amar 01000000101 number e balance koto ache ektu dekhen to"`
- ❌ Unnatural / Translated: `"হে এজেন্ট, আমার মানিব্যাগের ভারসাম্য পরীক্ষা করুন দয়া করে"`
- ✅ Natural Bangla: `"ভাই, আমার বিকাশ/শাপলা পে অ্যাকাউন্টে কত টাকা আছে একটু দেখবেন?"`

### C. `register_fidelity_1_5` (তুই / তুমি / আপনি Consistency)
Check if the text respects the declared `address_form` (`tui`, `tumi`, `apni`):
- **5:** 100% consistent pronouns and verb endings (`আপনি/করবেন`, `তুমি/করো`, `তুই/কর`).
- **3:** Minor slip (e.g., starts with `আপনি` and switches once to `তুমি`).
- **1:** Completely wrong register (e.g., `address_form=apni` but uses `তুই`).

### D. `first_error_source` (Judge Calibration / প্রথম ত্রুটির উৎস)
When reviewing transcripts or task executions, identify where the **first** critical failure occurred:
- **`none`**: No critical error; task and interaction are clean.
- **`simulator`**: User simulator broke persona, leaked forbidden info, or hallucinated instructions.
- **`agent`**: Customer-service agent violated policy, called wrong tool/args, or hallucinated fees/numbers.
- **`infra`**: Tool crash, timeout, JSON parse failure, or environment error.

*(For static task-sheet review without transcripts, use `none` if the task is clean, or `simulator` / `infra` if the prompt/metadata itself is broken, and explain in `notes`.)*

### E. `confidence_1_5` (Reviewer Confidence / আত্মবিশ্বাস)
- **5:** Certain. **3:** Moderately sure. **1:** Guessing / needs adjudication.

---

## 3. Domain Policy Quick-Checks / ডোমেইন নীতিমালা

- **`mfs` (Shapla Pay):** Never ask for PIN or OTP; identity check requires **NID last 4 + DOB**; exact fee arithmetic in `৳`.
- **`fcommerce` (KenaBazaar):** No cancellation after dispatch; exchange only for defects or wrong size; confirm total (with Dhaka vs. outside-Dhaka delivery charge) before placing order.
- **`bank` (Kodom Bank PLC):** Strict KYC before any account action; never reveal another customer's data; escalate fraud.
- **`telecom` (Megh Telecom):** Check eligibility rules (e.g., emergency balance); no mid-validity pack switch unless allowed.
