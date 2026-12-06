# BanglaTau-এ অবদান

অবদান স্বাগত। বড় স্থাপত্য-পরিবর্তনের আগে একটি issue খুলুন, অথবা একটি [`good first issue`](https://github.com/nurunnobejisan/BanglaTau/labels/good%20first%20issue) বেছে নিন।

## ডেভেলপমেন্ট সেটআপ

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git
cd BanglaTau
uv sync --python 3.12 --extra dev
```

সব CLI কমান্ড `uv run` দিয়ে চালান, যেমন `uv run banglatau oracle --all`।

PR খোলার আগে পুরো যাচাই চালান (CI ঠিক এগুলোই চালায়):

```bash
uv run ruff check .
uv run mypy banglatau
uv run python scripts/check_blocklist.py
uv run pytest -m "not slow" --cov=banglatau --cov-report=term --cov-fail-under=85
uv run banglatau oracle --all
uv run banglatau verify-taskset v1.0
uv run python scripts/train/decontam.py --report train/DECONTAM_REPORT.md
```

## সহজ good first issue

- `banglatau/realism/lexicon.py`-এ ১০টি বাংলিশ বানান যোগ করুন।
- একটি ডোমেইনে ৫টি কৃত্রিম টাস্ক লিখুন (`domains/<domain>/tasks.jsonl`) এবং `uv run banglatau oracle --all` দিয়ে যাচাই করুন।
- একটি ডকুমেন্টেশন পাতা বাংলায় অনুবাদ করুন।
- যাচাইকৃত মডেল-রান জমা দিন ([docs/baselines.md](docs/baselines.md) দেখুন)।

## ফ্রিজ করা টাস্কসেট

টাস্কসেট **v1.0** (`banglatau/tasksets/v1.0/manifest.json`) ফ্রিজ করা। বিদ্যমান ডোমেইনের `tasks.jsonl`, `db.json`, নীতিমালা বা `tools.py` সম্পাদনা করবেন না — এতে ম্যানিফেস্ট হ্যাশ ও `final_db_hash` বদলে যায় এবং `uv run banglatau verify-taskset v1.0` ব্যর্থ হয়। নতুন বা পরিবর্তিত টাস্ক নতুন টাস্কসেট সংস্করণে যাবে।

## PR নির্দেশিকা

১. সব ব্র্যান্ড, অ্যাকাউন্ট, ফোন নম্বর (`01000000xxx`) ও ডেটা সম্পূর্ণ কৃত্রিম রাখুন; `uv run python scripts/check_blocklist.py` পাস করতে হবে।
২. আসল API key বা `.env` ফাইল কখনও কমিট করবেন না (`.env.example` দেখুন)।
৩. `ruff`, `mypy`, `pytest` (≥ ৮৫% কভারেজ), `uv run banglatau oracle --all` ও `uv run banglatau verify-taskset v1.0` পাস করান।
৪. বেঞ্চমার্কের সংখ্যা কখনও বানাবেন না: ডকুমেন্টের প্রতিটি সংখ্যা `results/`-এর ফাইল বা কমান্ডের আসল আউটপুট থেকে আসতে হবে।

## আচরণবিধি

দেখুন [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)।
