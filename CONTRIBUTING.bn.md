# BanglaTau-এ অবদান

অবদান স্বাগত। বড় স্থাপত্য-পরিবর্তনের আগে একটি issue খুলুন, অথবা একটি [`good first issue`](https://github.com/nurunnobejisan/BanglaTau/labels/good%20first%20issue) বেছে নিন।

## ডেভেলপমেন্ট সেটআপ

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git
cd BanglaTau
uv sync --python 3.12 --extra dev
```

PR খোলার আগে পুরো যাচাই চালান:

```bash
uv run ruff check .
uv run mypy banglatau
uv run python scripts/check_blocklist.py
uv run pytest -m "not slow" --cov=banglatau --cov-report=term --cov-fail-under=85
uv run banglatau oracle --all
uv run banglatau verify-taskset v1.0
uv run python scripts/train/decontam.py --report train/DECONTAM_REPORT.md
```

## ফ্রিজ করা টাস্কসেট

টাস্কসেট **v1.0** (`eval/v1.0/manifest.json`) ফ্রিজ করা। বিদ্যমান `v1.0` ফাইল বা হ্যাশ পরিবর্তন করবেন না — নতুন টাস্ক পরবর্তী সংস্করণের ম্যানিফেস্টে যোগ করুন।

## PR নির্দেশিকা

১. সব ব্র্যান্ড, অ্যাকাউন্ট, ফোন নম্বর (`01000000xxx`) ও ডেটা সম্পূর্ণ কৃত্রিম রাখুন (`uv run python scripts/check_blocklist.py`)।
২. আসল API key বা `.env` ফাইল কখনও কমিট করবেন না (`.env.example` দেখুন)।
৩. `ruff`, `mypy`, `pytest` (≥ ৮৫% কভারেজ), `uv run banglatau oracle --all` ও `uv run banglatau verify-taskset v1.0` পাস করান।
৪. বেঞ্চমার্কের কোনো সংখ্যা বানাবেন না।

## আচরণবিধি

দেখুন [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)।
