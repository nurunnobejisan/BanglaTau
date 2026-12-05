# BanglaTau 🇧🇩

**বাংলা ও বাংলিশ টুল-কলিং এজেন্টদের জন্য চালনযোগ্য (executable) বেঞ্চমার্ক — চূড়ান্ত ডেটাবেস অবস্থার ভিত্তিতে স্কোর করা হয়।**

[![CI](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/ci.yml/badge.svg)](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/ci.yml)
[![code: MIT](https://img.shields.io/badge/code-MIT-yellow)](LICENSE)
[![data: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-blue)](LICENSE-DATA)

**🇬🇧 Read in English → [README.md](README.md)**

BanglaTau একটি সম্পূর্ণ স্থানীয়কৃত Tool-Agent-User বেঞ্চমার্ক (τ-bench ধাঁচে): একটি LLM ব্যবহারকারী-সিমুলেটর বাংলা, বাংলিশ বা মিশ্র ভাষায় কথা বলে; এজেন্টকে নীতিমালা (policy) মেনে ডোমেইন টুল কল করতে হয়; আর স্কোর হয় **চূড়ান্ত ডেটাবেস অবস্থা** এবং এজেন্ট ব্যবহারকারীকে কী বলেছে তার ওপর। এই রিপোজিটরির সব ব্র্যান্ড, নাম, অ্যাকাউন্ট ও লেনদেন **কৃত্রিম ও কাল্পনিক**।

## বৈশিষ্ট্য

- ৪টি ডোমেইন: MFS (`Shapla Pay`), ই-কমার্স (`KenaBazaar`), ব্যাংকিং (`Kodom Bank PLC`), টেলিকম (`Megh Telecom`)
- **১৯২/১৯২টি** টাস্ক ওরাকল-যাচাইকৃত (ফ্রিজ করা টাস্কসেট `v1.0`)
- C0–C3 ভাষা-শর্ত ম্যাট্রিক্স: প্রতি ট্রায়ালে ১৯২ × ৪ = **৭৬৮টি এপিসোড**
- `pass^k` ও ভাষা-বিশ্বস্ততা (language fidelity) মেট্রিক
- কোনো বানানো সংখ্যা নেই: লিডারবোর্ডের প্রতিটি সংখ্যা `results/` ফোল্ডারের আসল রান ফাইল থেকে তৈরি

## দ্রুত শুরু

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git && cd BanglaTau
uv sync --python 3.12 --extra dev
uv run banglatau oracle --all            # ১৯২/১৯২ টাস্ক সমাধানযোগ্য কি না যাচাই
uv run banglatau verify-taskset v1.0     # ফ্রিজ করা টাস্কসেটের হ্যাশ যাচাই
```

### অফলাইনে একটি এপিসোড চালান (API key ছাড়া, নির্ধারিত mock)

```bash
uv run banglatau run --domain mfs --agent mock/perfect --user mock/user \
  --condition banglish-user --trials 2 --dry-run --out /tmp/mock-mfs.json
uv run banglatau score /tmp/mock-mfs.json
```

mock রান সবসময় `dry_run: true` চিহ্নিত হয় এবং লিডারবোর্ডে কখনও ঢোকে না।

### আসল মডেলে চালান

```bash
uv sync --python 3.12 --extra dev --extra litellm
uv run banglatau run --domain mfs --agent openai/<model> --user anthropic/<model> \
  --condition banglish-user --trials 4
```

স্থানীয় Ollama মডেলের জন্য (`num_ctx >= 16384`):

```bash
BANGLATAU_OLLAMA_NUM_CTX=16384 uv run banglatau run --domain mfs \
  --agent ollama/qwen2.5:7b --user ollama/qwen2.5:7b \
  --condition banglish-user --trials 1
```

### Docker

```bash
docker build -t banglatau:v1.0 .
docker run --rm -w /tmp banglatau:v1.0 oracle --all
docker run --rm -w /tmp banglatau:v1.0 verify-taskset v1.0
```

## ডোমেইন ও টাস্ক সংখ্যা

নিচের সংখ্যাগুলো সরাসরি ফ্রিজ করা `domains/*/tasks.jsonl` ফাইল থেকে গণনা করা (টাস্কসেট `v1.0`):

| ডোমেইন | কাল্পনিক ব্র্যান্ড | টাস্ক | `easy` | `hard` | `refusal` | `bangla` / `mixed` |
|---|---|---:|---:|---:|---:|---:|
| `mfs` | **Shapla Pay** (মোবাইল ওয়ালেট) | 60 | 37 | 15 | 8 | 30 / 30 |
| `fcommerce` | **KenaBazaar** (ফেসবুক-পেজ শপ) | 54 | 34 | 11 | 9 | 27 / 27 |
| `bank` | **Kodom Bank PLC** | 43 | 28 | 11 | 4 | 22 / 21 |
| `telecom` | **Megh Telecom** | 35 | 22 | 9 | 4 | 18 / 17 |
| **মোট** | | **192** | **121** | **46** | **25** | **97 / 95** |

সব ফোন নম্বর সংরক্ষিত নকল প্যাটার্ন **`01000000xxx`**; NID-এর শেষ ৪ অঙ্ক সম্পূর্ণ কৃত্রিম।

## ভাষা শর্ত (Conditions)

| শর্ত | ব্যবহারকারীর ভাষা | নীতিমালা + DB লেখা | টুল স্কিমা |
|---|---|---|---|
| **C0** `en` | ইংরেজি | ইংরেজি | ইংরেজি |
| **C1** `bn-user` | বাংলা | ইংরেজি | ইংরেজি |
| **C2** `banglish-user` | বাংলিশ (নয়েজ সহ) | ইংরেজি | ইংরেজি |
| **C3** `bn-full` | বাংলা / মিশ্র | বাংলা | বাংলা বিবরণ |

## লিডারবোর্ড

> ⚠️ **এখনও কোনো ফলাফল নেই।** প্রথম যাচাইকৃত রান `results/`-এ আসার আগ পর্যন্ত লিডারবোর্ড সৎভাবে ফাঁকা অবস্থা দেখায়।

```bash
uv run banglatau leaderboard build
```

## মেট্রিক

- **টাস্ক রিওয়ার্ড:** `1` কেবল যদি (ক) চূড়ান্ত ডেটাবেসের হ্যাশ `final_db_hash`-এর সমান হয়, (খ) প্রতিটি `required_outputs` ব্যবহারকারীকে জানানো হয়, এবং (গ) কোনো `forbidden_actions` টুল-কল না হয়।
- **`pass^k`:** *k*-টি স্বাধীন ট্রায়ালের সবকটিতে সফল হওয়ার সম্ভাবনা।
- **ভাষা-বিশ্বস্ততা:** লিপি (script) মিল, সম্বোধন-রূপ মিল (গ্রাহককে কখনও "তুই" নয়; পূর্ণ শব্দ হিসেবে মেলানো হয়), এবং সংখ্যা-সামঞ্জস্য।
- `required_outputs` মেলানোর সময় বাংলা/ইংরেজি অঙ্ক (`১২৩` = `123`), কমা (`১,০০০` = `1000` = `1,000`), মুদ্রার বানান (`৳`, `Tk`, `BDT`, `taka`, `টাকা`), এবং সাধারণ বাংলিশ বানান সমতুল্য ধরা হয়। ভুল সংখ্যা কখনও মেলে না (`500` ≠ `1500`)।

## অবদান

সব CLI কমান্ড `uv run banglatau ...` দিয়ে চালান। বিস্তারিত: [CONTRIBUTING.bn.md](CONTRIBUTING.bn.md) (বাংলা) / [CONTRIBUTING.md](CONTRIBUTING.md) (English)।

## লাইসেন্স

কোড: MIT। ডেটা: CC BY 4.0।
