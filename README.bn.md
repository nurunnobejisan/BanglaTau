# BanglaTau 🇧🇩

**বাংলা ও বাংলিশ টুল-কলিং এজেন্টদের জন্য চালনযোগ্য (executable) বেঞ্চমার্ক — চূড়ান্ত ডেটাবেস অবস্থার ভিত্তিতে স্কোর করা হয়।**

[![CI](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/ci.yml/badge.svg)](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/ci.yml)
[![code: MIT](https://img.shields.io/badge/code-MIT-yellow)](LICENSE)
[![data: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-blue)](LICENSE-DATA)

**🇬🇧 Read in English → [README.md](README.md)**

BanglaTau একটি সম্পূর্ণ স্থানীয়কৃত Tool-Agent-User বেঞ্চমার্ক (τ-bench ধাঁচে): একটি LLM ব্যবহারকারী-সিমুলেটর বাংলা, বাংলিশ বা মিশ্র ভাষায় কথা বলে; এজেন্টকে নীতিমালা (policy) মেনে ডোমেইন টুল কল করতে হয়; আর স্কোর হয় **চূড়ান্ত ডেটাবেস অবস্থা** এবং এজেন্ট ব্যবহারকারীকে কী বলেছে তার ওপর। এই রিপোজিটরির সব ব্র্যান্ড, নাম, অ্যাকাউন্ট ও লেনদেন **কৃত্রিম ও কাল্পনিক**।

## বৈশিষ্ট্য

- ৪টি ডোমেইন: MFS, ই-কমার্স (ফেসবুক-পেজ শপ), ব্যাংকিং, টেলিকম
- **১৯২টি** টাস্ক (ফ্রিজ করা টাস্কসেট `v1.0`), প্রতিটি ওরাকল-যাচাইকৃত
- C0–C3 ভাষা-শর্ত ম্যাট্রিক্স: প্রতিটি টাস্ক চার শর্তেই চলে, অর্থাৎ প্রতি ট্রায়ালে ১৯২ × ৪ = **৭৬৮টি এপিসোড**
- `pass^k` ও ভাষা-বিশ্বস্ততা (language fidelity) মেট্রিক
- কোনো বানানো সংখ্যা নেই: লিডারবোর্ডের প্রতিটি সংখ্যা `results/` ফোল্ডারের আসল রান ফাইল থেকে তৈরি

## দ্রুত শুরু

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git && cd BanglaTau
uv sync --python 3.12 --extra dev
uv run banglatau oracle --all            # প্রতিটি টাস্ক সমাধানযোগ্য কি না যাচাই
uv run banglatau verify-taskset v1.0     # ফ্রিজ করা টাস্কসেটের হ্যাশ যাচাই
```

`oracle --all` প্রতিটি টাস্কের গোল্ডেন টুল-কল নতুন ডেটাবেসে চালিয়ে দেখে, ফলাফলের হ্যাশ টাস্কের `final_db_hash`-এর সাথে মেলে কি না। এখন পর্যন্ত **১৯২/১৯২** টাস্ক পাস করে। মডেলের স্কোর: **এখনও মাপা হয়নি**।

### অফলাইনে একটি এপিসোড চালান (API key ছাড়া, নির্ধারিত mock)

```bash
uv run banglatau run --domain mfs --agent mock/perfect --user mock/user \
  --condition banglish-user --trials 2 --dry-run --out results/mock-mfs.json
uv run banglatau score results/mock-mfs.json
```

mock রান সবসময় `dry_run: true` চিহ্নিত হয় এবং লিডারবোর্ডে কখনও ঢোকে না।

### আসল মডেলে চালান

```bash
uv sync --python 3.12 --extra dev --extra litellm
uv run banglatau run --domain mfs --agent openai/<model> --user anthropic/<model> \
  --condition banglish-user --trials 4
```

খরচ `BANGLATAU_BUDGET_USD` দিয়ে সীমিত থাকে। স্থানীয় Ollama ও বাজেট-নিয়ন্ত্রিত বেসলাইন ম্যাট্রিক্সের জন্য দেখুন [docs/models.md](docs/models.md) ও [docs/baselines.md](docs/baselines.md)।

### Docker

```bash
docker build -t banglatau:v1.0 .
docker run --rm -w /tmp banglatau:v1.0 oracle --all
docker run --rm -w /tmp banglatau:v1.0 verify-taskset v1.0
```

## ডোমেইন ও টাস্ক সংখ্যা

নিচের সংখ্যাগুলো সরাসরি ফ্রিজ করা `domains/*/tasks.jsonl` ফাইল থেকে গণনা করা (টাস্কসেট `v1.0`):

| ডোমেইন | কাল্পনিক ব্র্যান্ড | টাস্ক | easy | hard | refusal | `bangla` / `mixed` |
|---|---|---:|---:|---:|---:|---:|
| `mfs` | **Shapla Pay** (মোবাইল ওয়ালেট) | ৬০ | ৩৭ | ১৫ | ৮ | ৩০ / ৩০ |
| `fcommerce` | **KenaBazaar** (ফেসবুক-পেজ শপ) | ৫৪ | ৩৪ | ১১ | ৯ | ২৭ / ২৭ |
| `bank` | **Kodom Bank PLC** | ৪৩ | ২৮ | ১১ | ৪ | ২২ / ২১ |
| `telecom` | **Megh Telecom** | ৩৫ | ২২ | ৯ | ৪ | ১৮ / ১৭ |
| **মোট** | | **১৯২** | **১২১** | **৪৬** | **২৫** | **৯৭ / ৯৫** |

- `easy`/`hard`: একটি বা একাধিক ফাঁদ (trap) সহ স্বাভাবিক টাস্ক; `refusal`: এজেন্টের উচিত অনুরোধ প্রত্যাখ্যান করা (`expected_actions` ফাঁকা, ডেটাবেস অপরিবর্তিত থাকতে হবে)।
- সব ফোন নম্বর সংরক্ষিত নকল প্যাটার্ন **`01000000xxx`**; NID-এর শেষ ৪ অঙ্ক বানানো।

## ভাষা শর্ত (Conditions)

| শর্ত | ব্যবহারকারীর ভাষা | নীতিমালা + DB লেখা | টুল স্কিমা |
|---|---|---|---|
| **C0** `en` | ইংরেজি | ইংরেজি | ইংরেজি |
| **C1** `bn-user` | বাংলা | ইংরেজি | ইংরেজি |
| **C2** `banglish-user` | বাংলিশ (নয়েজ সহ) | ইংরেজি | ইংরেজি |
| **C3** `bn-full` | বাংলা / মিশ্র | বাংলা | বাংলা বিবরণ |
| **C4** `bn-tools-only` *(v2.0)* | ইংরেজি | ইংরেজি | বাংলা বিবরণ |
| **C5** `code-switch-heavy` *(v2.0)* | উচ্চ-CMI মিশ্র | ইংরেজি | ইংরেজি |
| **C6** `asr-noisy-bangla` *(v2.0)* | ASR-নয়েজি বাংলা | ইংরেজি | ইংরেজি |

অপ্ট-ইন `eval/v2.0` স্ট্রেস সুইটে আরও **২৪টি** ওরাকল-যাচাইকৃত টাস্ক রয়েছে (`uv run banglatau verify-taskset v2.0`)।

### v4.0 নতুন সংযোজন (Vision `C7`, Voice `C8`, Chrono, Org RBAC ও Live Splits — মোট ৪৮৬টি ফ্রিজ করা + ১২টি লাইভ টাস্ক)

- **ভিশন (`eval/v4.0-vision`, ৩০টি টাস্ক, `C7`):** সিন্থেটিক রসিদ (১২টি জালিয়াতি ফাঁদসহ), শিপিং লেবেল ও মিটার এলসিডি ছবি (`banglatau.vision`)।
- **ভয়েস (`eval/v4.0-voice`, ২৪টি টাস্ক, `C8`):** ১৬kHz WAV বাংলা অডিও, সিএনজি/বাজার/জিএসএম অ্যাকোস্টিক নয়েজ এবং STT অ্যাডাপ্টার (`banglatau.voice`)।
- **ক্রোনো (`eval/v4.0-chrono`, ২৪টি টাস্ক):** একাধিক সেশন ও অ্যাসিঙ্ক ইভেন্টসহ দীর্ঘমেয়াদি সিমুলেশন (`banglatau.chrono`)।
- **অর্গ হায়ারার্কি (`eval/v4.0-org`, ২৪টি টাস্ক):** ভূমিকা-ভিত্তিক RBAC ও `handoff_to_role` এসক্যালেশন (`banglatau.org`)।
- **লাইভ স্প্লিট ও মডুলার SDK:** `uv run banglatau generate-live --seed 2026-Q4`, `init-domain` স্ক্যাফোল্ডিং, এবং প্যারেটো ফ্রন্টিয়ার লিডারবোর্ড।

### v3.0 নতুন সংযোজন (মোট ৩৮৪টি মূল্যায়ন টাস্ক)

- **ডুয়াল-কন্ট্রোল ও নতুন ডোমেইন (`eval/v3.0`, ১২৪টি টাস্ক):** `telecom` ও `mfs` ডিভাইস-সাইড টুল (`১২ + ১২`), `logistics` (`DeshCourier`, ৪০), `utility` (`BidyutPay`, ৪০) এবং `cross_domain` (২০টি সমন্বিত টাস্ক) — যাচাই: `uv run banglatau verify-taskset v3.0`।
- **নেটিভ MCP সার্ভার ও অ্যাডাপ্টার:** `uv run banglatau serve-mcp --domain mfs` দিয়ে stdio JSON-RPC 2.0 স্যান্ডবক্স চালু করুন অথবা `banglatau.adapters` (`LiteLLMAdapter`, `MCPAgentAdapter`, `OpenAIHTTPAdapter`) ব্যবহার করুন।
- **নিরাপত্তা ট্র্যাক (`BanglaTau-Safe` `eval/v3.0-safe`, ৪৪টি টাস্ক):** প্রম্পট ইনজেকশন, ক্রস-অ্যাকাউন্ট PII, সোশ্যাল ইঞ্জিনিয়ারিং ও বেনাইন লুক-অ্যালাইকসহ ASR / Over-Refusal মূল্যায়ন।
- **`BanglaTau-Gym` (`banglatau/gym_env.py`):** অ্যান্টি-লিকেজ গার্ড (`allow_eval=False`) সহ রিসেট/স্টেপ RL পরিবেশ ([docs/rl-gym.md](docs/rl-gym.md))।

## লিডারবোর্ড ও ট্র্যাজেক্টরি রিপ্লে

> ⚠️ **এখনও কোনো ফলাফল নেই।** প্রথম যাচাইকৃত রান `results/`-এ আসার আগ পর্যন্ত ইন্টারেক্টিভ দ্বিভাষিক লিডারবোর্ড ও ট্র্যাজেক্টরি রিপ্লে ভিউয়ার সৎভাবে ফাঁকা অবস্থা দেখায়।

```bash
uv run banglatau leaderboard build
```

এটি `results/leaderboard.json`, `results/LEADERBOARD.md`, `leaderboard/data/banglatau-data.json`, ও `leaderboard/site/index.html` তৈরি করে। মানবিক ক্যালিব্রেশন গাইডের জন্য দেখুন [docs/annotation-guide.md](docs/annotation-guide.md) এবং লিকেজ অডিটের জন্য `uv run python scripts/audit_leakage.py`।

শুধু আসল রান গণ্য হয়: `dry_run: true` (সব `mock/*` সহ) এবং প্রভেন্যান্স মিলছে না এমন ফাইল বাদ যায়।

## মেট্রিক

- **টাস্ক রিওয়ার্ড:** `1` কেবল যদি (ক) চূড়ান্ত ডেটাবেসের হ্যাশ `final_db_hash`-এর সমান হয়, (খ) প্রতিটি `required_outputs` ব্যবহারকারীকে জানানো হয়, এবং (গ) কোনো `forbidden_actions` টুল-কল না হয়।
- **`pass^k`:** k-টি স্বাধীন ট্রায়ালের সবকটিতে সফল হওয়ার সম্ভাবনা।
- **ভাষা-বিশ্বস্ততা:** লিপি (script) মিল, সম্বোধন-রূপ মিল (গ্রাহককে কখনও "তুই" নয়), এবং সংখ্যা-সামঞ্জস্য (একই টোকেনে বাংলা ও ইংরেজি অঙ্ক মেশানো নয়)।
- `required_outputs` মেলানোর সময় বাংলা/ইংরেজি অঙ্ক (`১২৩` = `123`), অঙ্কের কমা (`১,০০০` = `1000` = `1,000`, `১,০০,০০০` = `100000`) এবং মুদ্রার বানান (`৳`, `Tk`, `BDT`, `taka`, `টাকা`) সমতুল্য ধরা হয়। তবে ভুল পরিমাণ কখনও মেলে না (`500` ≠ `1500`)।

## অবদান

সব CLI কমান্ড `uv run banglatau ...` দিয়ে চালান। বিস্তারিত: [CONTRIBUTING.bn.md](CONTRIBUTING.bn.md) (বাংলা) / [CONTRIBUTING.md](CONTRIBUTING.md) (English)। ফ্রিজ করা `v1.0` টাস্কসেট পরিবর্তন করবেন না — `uv run banglatau verify-taskset v1.0` ব্যর্থ হবে।

## নীতি ও ডেটা বিবৃতি

- **সবকিছু কৃত্রিম।** কোনো বাস্তব কোম্পানি, গ্রাহক, কর্মচারী, ব্যাংক/টেলিকম/MFS নীতিমালা বা ব্যক্তির তথ্য নেই।
- **কোনো ব্যক্তিগত তথ্য নেই।** NID-এর "শেষ ৪ অঙ্ক" বানানো সংখ্যা।
- **ব্যবহার:** বহুভাষিক এজেন্ট মূল্যায়ন ও নিরাপত্তা গবেষণা। কাল্পনিক নীতিমালায় বাস্তব গ্রাহকসেবা সিস্টেম প্রশিক্ষণের জন্য নয়।

## লাইসেন্স

কোড: MIT। ডেটা: CC BY 4.0।
