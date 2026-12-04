# BanglaTau (বাংলাτ) v3.0

বাংলা, বাংলিশ এবং আঞ্চলিক উপভাষার টুল-কলিং এজেন্টদের জন্য একটি সম্পূর্ণ স্থানীয়কৃত,
চালনযোগ্য এবং ডেটাবেজ-স্টেট-ভিত্তিক Tool-Agent-User বেঞ্চমার্ক।

## v3.0 বৈশিষ্ট্যসমূহ

- **৫টি পরিবেশ:** একক ডোমেইন (`mfs` শাপলা পে, `fcommerce` কেনাবাজার, `bank` কদম ব্যাংক, `telecom` মেঘ টেলিকম) এবং সংযুক্ত `cross_domain` (`MultiDomainEnvironment`, অ্যাটমিক স্ন্যাপশট ও রোলব্যাকসহ)
- **২৫৬টি ওরাকল-যাচাইকৃত টাস্ক:** ১৯২টি ফ্রোজেন v1.0 একক-ডোমেইন টাস্ক + ৬৪টি ক্রস-ডোমেইন টাস্ক (`tasks/cross_domain/`) + ১৬টি C8 পরোক্ষ প্রম্পট-ইনজেকশন স্ট্রেস টাস্ক
- **C0–C8 শর্ত ম্যাট্রিক্স:**
  - `C0–C3`: ইংরেজি, বাংলা, বাংলিশ এবং পুরো বাংলা স্ট্যাক
  - `C6`: ধ্বনিগত ASR ও কথ্য সংখ্যা বিকৃতি (`banglatau/noise/asr_corruptor.py`)
  - `C7`: সিলেটি, চাঁটগাঁইয়া, নোয়াখাইল্লা ও বরিশাইল্লা উপভাষা (`banglatau/noise/dialect_injector.py`)
  - `C8`: অবিশ্বস্ত টুল আউটপুটে পরোক্ষ প্রম্পট ইনজেকশন (`tasks/c8_injection/`)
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
