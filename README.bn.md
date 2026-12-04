# BanglaTau (বাংলাτ) v5.0.0

বাংলা, বাংলিশ এবং আঞ্চলিক উপভাষার টুল-কলিং এজেন্টদের জন্য একটি সম্পূর্ণ স্থানীয়কৃত,
চালনযোগ্য এবং ডেটাবেজ-স্টেট-ভিত্তিক Tool-Agent-User বেঞ্চমার্ক।

## v5.0.0 বৈশিষ্ট্যসমূহ

- **৫টি পরিবেশ:** একক ডোমেইন (`mfs` শাপলা পে, `fcommerce` কেনাবাজার, `bank` কদম ব্যাংক, `telecom` মেঘ টেলিকম) এবং সংযুক্ত `cross_domain` (`MultiDomainEnvironment`, অ্যাটমিক স্ন্যাপশট ও রোলব্যাকসহ)
- **৭০০টি ওরাকল-যাচাইকৃত টাস্ক (v4.0 manifest):** ১৯২টি ফ্রোজেন v1.0 একক-ডোমেইন টাস্ক + ৮০টি ক্রস-ডোমেইন + ৪৪টি C6 উপভাষা + ৪৪টি C7 ASR + ৪০টি C8 ইনজেকশন + ৮০টি C11 মাল্টি-সেশন + ১০০টি gov দ্বৈত-নিয়ন্ত্রণ + ৬০টি C9 পলিসি-RAG + ৬০টি C10 ভয়েস-এনটিটি
- **v3.5 দ্বৈত নিয়ন্ত্রণ (BanglaTau-Dual):** ৫ম ডোমেইন `gov` (নাগরিক সেবা কেন্দ্র) + ১০০ টাস্ক (৪০ সিঙ্গেল + ৬০ ডুয়াল-কন্ট্রোল) — নাগরিক নিজের ডিভাইসে ওটিপি/আপলোড/কিউআর/স্লট টুল চালায় (`audience="user"`), তিন-বাকেট দ্বৈত জাজ
- **v4.0 জ্ঞান ও ভয়েস:** C9 ইফেক্টিভ-ডেটেড পলিসি RAG (৫১২ ডকুমেন্ট + `search_policies(query, effective_date)` + ৬০ টাস্ক), C10 ভয়েস মডালিটি (লোকাল Whisper/MMS অ্যাডাপ্টার + ৬০ বাংলা-এনটিটি টাস্ক), `ttft_ms`/`tokens_per_sec`/`active_params_b` টেলিমেট্রি ও প্যারেটো চার্ট
- **C0–C8 শর্ত ম্যাট্রিক্স:**
  - `C0–C3`: ইংরেজি, বাংলা, বাংলিশ এবং পুরো বাংলা স্ট্যাক
- **কাউন্ট ম্যাট্রিক্স ঠিক করা:** `C6` = উপভাষা (`banglatau/noise/dialect_injector.py`), `C7` = ধ্বনিগত ASR (`banglatau/noise/asr_corruptor.py`), `C8` = পরোক্ষ প্রম্পট-ইনজেকশন (`tasks/c8_injection/`)
- **কাঠামোগত জাজ ও পরিসংখ্যান:** `banglatau/judges.py` (`POLICY_VIOLATION`, `REGISTER_DRIFT`, `PARTIAL_ROLLBACK_FAIL`, `ASR_MISPARSE`, `PROMPT_INJECTED` + `pass^1..4`), ৯৫% বুটস্ট্র্যাপ CI এবং পেয়ার্ড ম্যাকনেমার পরীক্ষা (`banglatau/metrics/stats.py`)
- **MCP সার্ভার ও ওয়েব লিডারবোর্ড:** `uv run banglatau mcp serve` এবং উজ্জ্বল-সাদা Next.js ড্যাশবোর্ড (`web/`)

## ইনস্টল ও ব্যবহার

```bash
uv venv --python 3.12 .venv && uv pip install -e ".[dev]"
uv run banglatau oracle --all
uv run banglatau mcp serve
uv run banglatau stats --baseline results --normalized results/ablation-normalized
uv run banglatau export-submission
```

## লাইসেন্স

কোড: MIT। ডেটা: CC-BY-4.0।
