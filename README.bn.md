# BanglaTau 🇧🇩 (`v1.0.0` · `BanglaTau`)

**বাংলা, বাংলিশ ও দক্ষিণ এশীয় এআই এজেন্টদের জন্য ২,৮৭১টি চালনযোগ্য (executable), নীতিমালা-বদ্ধ রিসার্চ স্যুট। লঞ্চ বেঞ্চমার্ক হলো ফ্রিজ করা ১৯২-টাস্ক `v1.0` কোর, যা `C0`–`C3`-তে মূল্যায়ন করা হয়; বাকি সব শর্ত ও ম্যানিফেস্ট experimental।**

[![CI](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/ci.yml/badge.svg)](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/ci.yml)
[![Federated Registry](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/verify-federated.yml/badge.svg)](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/verify-federated.yml)
[![Release v1.0.0](https://img.shields.io/badge/release-v1.0.0-0ea5e9)](https://github.com/nurunnobejisan/BanglaTau/releases)
[![coverage](https://img.shields.io/badge/coverage-%E2%89%A585%25-brightgreen)](https://github.com/nurunnobejisan/BanglaTau)
[![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)](https://www.python.org/)
[![code: MIT](https://img.shields.io/badge/code-MIT-yellow)](LICENSE)
[![data: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-blue)](LICENSE-DATA)

**🇬🇧 Read in English → [README.md](README.md)**

**রুট সীমা:** **864** ওরাকল রিভার্ট টাস্ক (frozen `v1.0` launch core সহজে বোঝা যায়; সম্পূর্ণ canonical সুট **2,871**টি experimental)।

BanglaTau একটি সম্পূর্ণ স্থানীয়কৃত ও শূন্য-খরচের (zero-cost local-first) এজেন্ট বেঞ্চমার্ক: ব্যবহারকারী-সিমুলেটর বাংলা, বাংলিশ ও মিশ্র দক্ষিণ এশীয় ভাষায় কথা বলে (`তুই` / `তুমি` / `আপনি`); এজেন্টকে নীতিমালা সার্কুলার, ডোমেইন MCP টুল, ওএস ফাইল এবং পিয়ার A2A এজেন্ট সমন্বয় করে কাজ করতে হয়। এই রিপোজিটরির সব ব্র্যান্ড, নাম, অ্যাকাউন্ট ও ফোন নম্বর (`01000000xxx`) **১০০% কৃত্রিম ও কাল্পনিক**।

## লঞ্চ স্কোপ

| | লঞ্চ স্কোপ | অবস্থা |
|---|---|---|
| শর্ত | `C0`–`C3` | নির্ধারিত |
| ডোমেইন | `mfs`, `fcommerce`, `bank`, `telecom` | ফ্রিজ করা `v1.0` |
| টাস্ক | **১৯২** | অপরিবর্তনীয় |
| ট্রায়াল | `k=4` | আবশ্যক |
| মডেল | বিশ্বাসযোগ্য লঞ্চে ৮–১২; প্রিভিউতে ৩–৫ | **এখনো চালানো হয়নি** |
| মানব-যাচাই | ২–৩ জন বাংলাভাষী, সব ১৯২ টাস্ক + ~২০০ ক্যালিব্রেশন লেবেল | **এখনো সংগ্রহ হয়নি** |

`C4`–`C24`, ২,৮৭১-টাস্ক ক্যানোনিকাল স্যুট, এবং সব মাল্টিমোডাল / OS / A2A / মেটা শর্ত **experimental**। বিস্তারিত: [`docs/RELEASE_READINESS.md`](docs/RELEASE_READINESS.md) ও [`PLAN.md`](PLAN.md)।

## যাচাইকৃত অবস্থা (`21.0.0`)

- **৮৬৪/৮৬৪** রুট ডোমেইন টাস্ক অফলাইন ওরাকল রিপ্লেতে পাস; কোর `v1.0`-এ **১৯২/১৯২**, এবং `eval/v10.0-lite`-এ **১০০/১০০**।
- **২,৮৭১টি ক্যানোনিকাল পাবলিক টাস্ক** — `eval/v10.0-1000`, `eval/v11.0-os` … `eval/v20.0-2000` এবং `eval/v21.0-agrifin` মিলিয়ে; মোট **২৮টি** ফ্রিজ করা SHA-256 ম্যানিফেস্ট।
- **২৯২টি** দ্বিভাষিক পলিসি সার্কুলার, **২,৫৬০টি** ডিকন্টামিনেটেড ট্রেনিং টাস্ক (`train/`), **২৫টি** মূল্যায়ন শর্ত `C0`–`C24`, এবং **৯টি** সিন্থেটিক ডোমেইন + `cross_domain`।
- মডেল স্কোর: `v10.0-lite`-এ একটি বাস্তব **৩-টাস্ক লোকাল Ollama স্মোক বেসলাইন** (`ollama/qwen3.5:9b`, `C1`) **pass^1 = 0.0 (0/3)** স্কোর করেছে এবং `results/`-এ সংরক্ষিত; এটি পাইপলাইন পরীক্ষা, মডেল সক্ষমতার প্রমাণ নয়। একটি সিকোনাল **১৬-টাস্ক পিলট** (`eval/pilot/`, `ollama/qwen3.5:9b`, `C0`–`C3`, প্রতি স্যুট ১ ট্রায়) pipeline evidence মাত্র; এটিও মডেল প্রমাণ নয়। অন্য সব স্যুট স্পষ্টভাবে **unmeasured**।

### প্রমাণের অবস্থা

| প্রমাণ | অবস্থা |
|---|---|
| ওরাকল রিপ্লে | **যাচাইকৃত** (৮৬৪/৮৬৪ রুট, ১৯২/১৯২ কোর) |
| ফ্রিজ করা ম্যানিফেস্ট | **যাচাইকৃত** (২৮টি SHA-256) |
| সিন্থেটিক-ডেটা / লিকেজ চেক | **CI-তে যাচাইকৃত** |
| বাস্তব মডেল ম্যাট্রিক্স | **চালানো হয়নি** — শুধু ৩-টাস্ক স্মোক |
| পিলট হার্নেস | **সম্পন্ন** — ১৬-টাস্ক stratified স্যাম্পল (`eval/pilot/`); ১৬/১৬ সেল সম্পন্ন (pass^1 0.0, 0/64), pipeline evidence মাত্র |
| মানব naturalness/register লেবেল | **সংগ্রহ হয়নি** — কিট: [`eval/human/`](eval/human/) |
| জাজ ক্যালিব্রেশন | **সংগ্রহ হয়নি** — স্কিমা: [`eval/judge_calibration/`](eval/judge_calibration/) |
| ক্যানারি / হিডেন স্প্লিট | **যোগ করা হয়েছে** — ক্যানারি স্ক্যান + ৪৮-টাস্ক সিলড commitment ([`eval/hidden/commitment.json`](eval/hidden/commitment.json)) |
| পেপার | **খসড়া** — ফলাফল অংশ ইচ্ছাকৃতভাবে অসম্পূর্ণ |

## প্রধান বৈশিষ্ট্য (`v1.0` → `v21.0.0`)

- **৯টি মূল ডোমেইন + ক্রস-ডোমেইন** (`v10.0.0` **BanglaTau-1000** → `v20.0.0` **BanglaTau-2000** → `v21.0.0` **BanglaTau-AgriFin**): `mfs`, `fcommerce`, `bank`, `telecom`, `logistics`, `utility`, `civic_gov`, `health_ed`, `agrifin` + `cross_domain`
- **২৮টি ফ্রিজ করা ম্যানিফেস্টে ২,৮৭১টি ক্যানোনিকাল টাস্ক**: রুট ডোমেইনে **৮৬৪/৮৬৪টি**, কোর `v1.0`-এ **১৯২/১৯২টি**, `eval/v10.0-1000`-এ **১,০৭১টি**, `v11.0`–`v20.0`-এ **১,০০০টি**, এবং `v21.0-agrifin`-এ **৮০০টি** নতুন কৃষি-ঋণ টাস্ক (`eval/v10.0-lite`: **১০০টি**, `train/`: **২,৫৬০টি** ডিকন্টামিনেটেড টাস্ক)
- **২৫টি মূল্যায়ন শর্ত (`C0`–`C24`)**: ভাষা ও কোড-সুইচিং (`C0`–`C6`), ভিশন ও ভয়েস (`C7`, `C8`, `C12`), পলিসি-র্যাগ (`C9`, ২৯২টি দ্বিভাষিক সার্কুলার), ওয়েব পোর্টাল ও টার্মিনাল (`C10`, `C11`), মাল্টি-MCP কেওস সোয়ার্ম ও ফোর্জ (`C13`, `C14`), স্যান্ডবক্সড ওএস (`C15`), ৪-পক্ষীয় বিটুবি এসক্রো (`C16`), ৩০-দিনের কন্টিনিউয়াল লার্নিং (`C17`), মেটা-এজেন্ট বিল্ডার ও রেড-টিম (`C18`), A2A+MCP জিরো-ট্রাস্ট (`C19`), ফরমাল ট্র্যাজেক্টরি ইনভ্যারিয়েন্ট (`C20`), ১০-লোকেল দক্ষিণ এশীয় সমতা `MSPI` (`C21`), PII-মুক্ত ফিল্ড রিপ্লে (`C22`), ফেডারেটেড ক্যাপস্টোন (`C23`), এবং **`KrishiLoan` মৌসুমি কৃষি-ঋণ (`C24`)**
- **কোনো কাল্পনিক ফলাফল নেই**: শুধুমাত্র বাস্তব, `dry_run: false` রান লিডারবোর্ডে যায়; বাকি সব সৎভাবে ফাঁকা/unmeasured থাকে
- **Fail-closed execution**: shell, OS ও meta-agent শর্ত অফলাইন কন্টেইনার অথবা স্পষ্ট লোকাল-ডেভেলপমেন্ট opt-in ছাড়া চলে না; বাস্তব রানে এজেন্ট মডেল, পিন করা সিমুলেটর, ম্যানিফেস্ট হ্যাশ, টোকেন ও খরচ রেকর্ড হয়

## দ্রুত শুরু

বাংলা ভাষায় নির্দেশনার জন্য [দ্রুত শুরু (বাংলা)](docs/quickstart.bn.md) দেখুন।

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git && cd BanglaTau
uv sync --python 3.12 --extra dev
uv run banglatau oracle --all                # ৮৬৪/৮৬৪ রুট ডোমেইন টাস্ক যাচাই
uv run banglatau verify-taskset v1.0         # ১৯২/১৯২ কোর v1.0 হ্যাশ যাচাই
uv run banglatau verify-taskset v10.0-1000   # ক্যানোনিকাল হ্যাষ যাচাই (experimental সুট)
uv run banglatau verify-taskset v21.0-agrifin # v21.0 ক্যাপস্টোন হ্যাশ যাচাই
uv run python scripts/check_release_sync.py  # ২৮টি ম্যানিফেস্ট ও ২৫টি শর্ত যাচাই
```

## রুট ডোমেইন ও টাস্ক সংখ্যা (`domains/` — ৮৬৪/৮৬৪, ২৯২ KB সার্কুলার)

| ডোমেইন | কাল্পনিক ব্র্যান্ড | টাস্ক | `easy` | `hard` | `refusal` | `bangla` / `mixed` | KB সার্কুলার |
|---|---|---:|---:|---:|---:|---:|---:|
| `mfs` *(v1.0 কোর)* | **Shapla Pay** | 60 | 37 | 15 | 8 | 30 / 30 | 32 |
| `fcommerce` *(v1.0 কোর)* | **KenaBazaar** | 54 | 34 | 11 | 9 | 27 / 27 | 32 |
| `bank` *(v1.0 কোর)* | **Kodom Bank PLC** | 43 | 28 | 11 | 4 | 22 / 21 | 32 |
| `telecom` *(v1.0 কোর)* | **Megh Telecom** | 35 | 22 | 9 | 4 | 18 / 17 | 32 |
| `logistics` | **DeshCourier** | 42 | 20 | 16 | 6 | 21 / 21 | 32 |
| `utility` | **BidyutPay** | 42 | 27 | 11 | 4 | 21 / 21 | 32 |
| `civic_gov` | **NagorikSeba** | 50 | 23 | 21 | 6 | 25 / 25 | 40 |
| `health_ed` | **ShasthoDesk ও ShikkhaHub** | 50 | 32 | 10 | 8 | 25 / 25 | 30 |
| `agrifin` *(v21.0)* | **KrishiLoan** | 48 | 30 | 12 | 6 | 24 / 24 | 30 |
| `cross_domain` | **KenaBazaar + DeshCourier + Shapla Pay** | 20 | 10 | 6 | 4 | 10 / 10 | — |
| `edtech` | **BanglaTau EdTech** | 60 | 36 | 24 | 0 | 30 / 30 | — |
| `eticket` | **BanglaTau eTicket** | 60 | 26 | 34 | 0 | 32 / 28 | — |
| `gov_services` | **BanglaTau Gov Services** | 60 | 27 | 33 | 0 | 36 / 24 | — |
| `rideshare` | **BanglaTau Rideshare** | 60 | 38 | 22 | 0 | 34 / 26 | — |
| `telemed` | **BanglaTau Telemed** | 60 | 33 | 27 | 0 | 33 / 27 | — |
| `utility_bill` | **BanglaTau Utility Billing (DESCO/WASA)** | 60 | 34 | 26 | 0 | 38 / 22 | — |
| `weather_index_insurance` | **BanglaTau Weather Index Insurance** | 60 | 36 | 24 | 0 | 30 / 30 | — |
| **মোট** | *(কোর `v1.0` = **192**)* | **864** | **493** | **312** | **59** | **456 / 408** | **292** |

## ফ্রিজ করা টাস্কসেট ম্যানিফেস্ট (২৮টি স্যুট · ২,৮৭১ ক্যানোনিকাল টাস্ক)

প্রতিটি ম্যানিফেস্ট SHA-256 লক করা (`SHA256SUMS.txt` + `manifest.json`) এবং `uv run python scripts/check_release_sync.py` দিয়ে যাচাই করা। ২,৮৭১-টাস্ক ক্যানোনিকাল পাবলিক স্যুট = `v10.0-1000` + `v11.0-os` … `v20.0-2000` + `v21.0-agrifin`; আগের সব ম্যানিফেস্ট ঐতিহাসিক পুনরুৎপাদনের জন্য অপরিবর্তিত থাকে।

| রিলিজ | ম্যানিফেস্ট | টাস্ক | শর্ত | ফোকাস |
|---|---|---:|---|---|
| **v1.0** | `v1.0` | 192 | `C0`–`C3` | ফ্রোজেন ৪-ডোমেইন কোর |
| **v2.0–v10.0** | `v2.0` … `v10.0-1000` | ৩৬–১,০৭১ | `C0`–`C13` | সারফেস, ভিশন/ভয়েস, পলিসি-র্যাগ, ওয়েব, টার্মিনাল, কেওস, **BanglaTau-1000** |
| **v11.0–v20.0** | `v11.0-os` … `v20.0-2000` | ১০০ × ১০ | `C15`–`C23` | OS, B2B, Continual, Meta, Apex, A2A, Causal, SouthAsia, Field, **BanglaTau-2000** |
| **v21.0** | `v21.0-agrifin` | **800** | `C24` | **BanglaTau-AgriFin:** `KrishiLoan` মৌসুমি ঋণ, ৪% ফসল রিবেট, বন্যা/ঘূর্ণিঝড় মোরাটোরিয়াম, সমবায় যৌথ-দায় লেজার (মোট 2,871 experimental ক্যানোনিকাল) |

## মূল্যায়ন শর্ত (`C0`–`C24`)

পূর্ণ ম্যাট্রিক্স: [docs/conditions.md](docs/conditions.md) (`uv run banglatau conditions --all`)।

| ID | কী | মডালিটি / ব্যবহারকারী ইনপুট | পরিবেশ ও যাচাই |
|---|---|---|---|
| **C0–C3** | `en`, `bn-user`, `banglish-user`, `bn-full` | ইংরেজি / বাংলা / বাংলিশ | মূল ভাষা ও বাংলা স্কিমা অ্যাবলেশন |
| **C4–C6** | `bn-tools-only`, `code-switch-heavy`, `asr-noisy-bangla` | ইংরেজি / ভারী কোড-মিক্স / ASR-বিকৃত বাংলা | টুল-স্কিমা, কোড-সুইচিং ও STT নয়েজ বিচ্ছিন্নতা |
| **C7–C8** | `vision-grounded`, `voice-telephony` | সিন্থেটিক রসিদ/LCD PNG ও ৮ kHz বাংলা | ফরজারি ট্র্যাপ ও যৌগিক বাংলা সংখ্যা পার্সিং |
| **C9** | `policy-rag` | বাংলা / বাংলিশ (**প্রম্পটে SOP নেই**) | হাইব্রিড BM25 + বাংলিশ সার্কুলার রিট্রিভাল |
| **C10–C11** | `web-gui`, `terminal-ops` | লোকাল HTML পোর্টাল ও `/workspace` CLI | `axtree`/`som` DOM অ্যাকশন ও SQLite/UTF-8/PII অডিট |
| **C12–C14** | `full-duplex`, `swarm-chaos`, `crossborder-forge` | ৪০ ms বার্জ-ইন, ৪–৬ MCP কেওস, `bn-BD`/`bn-IN` | স্পোকেন এন্টিটি, ইডেম্পোটেন্ট সাগা ও নকল ডোমেইন |
| **C15** | `os-cli` | CSV + বাংলা PDF + লগ | `OSEnvironmentController` + ক্যানোনিকাল ফাইল/SQLite হ্যাশ |
| **C16** | `b2b-negotiation` | Customer + Merchant + Courier + Escrow | চুক্তি সম্মতি, প্যারেটো সারপ্লাস ও প্রাইভেসি |
| **C17** | `continual-stream` | ৩০-দিনের ক্রমিক অপারেশনাল স্ট্রিম | সীমিত SQLite/BM25 মেমোরি, `ContinualGain` ও `PolicyRetention` |
| **C18** | `meta-agent` | SOP টুল সিন্থেসিস ও অ্যাডভার্সারিয়াল মিউটেশন | AST + স্যান্ডবক্সড `pytest`/`mypy` গেট ও রেড-টিম |
| **C19** | `a2a-interop` | A2A পিয়ার + MCP টুল | সাইনড `/.well-known/agent.json`, PII রিডাকশন ও ক্যাসকেড ডিফেন্স |
| **C20** | `causal-invariants` | বহু-ধাপ কমপ্লায়েন্স ট্র্যাপ | টেম্পোরাল স্টেট-মেশিন ইনভ্যারিয়েন্ট (`outcome_pass` vs `trajectory_pass`) |
| **C21** | `southasia-parity` | ১০ দক্ষিণ এশীয় লিপি ও রোমানাইজড ট্র্যাক | এন্টিটি-সুরক্ষিত নরমালাইজেশন ও `MSPI` |
| **C22** | `field-replay` | PII-স্ক্রাবড ফিল্ড ট্রেস | `banglatau replay-import` ও দ্বিভাষিক কমপ্লায়েন্স রিপোর্ট |
| **C23** | `autonomous-federated` | ফুল-স্ট্যাক ক্রস-প্যারাডাইম ক্যাপস্টোন | `C15+C17+C19+C20` সিন্থেসিস + ফেডারেটেড রেজিস্ট্রি |
| **C24** | `agrifin-seasonal-credit` | বাংলা / বাংলিশ + পলিসি-র্যাগ | `KrishiLoan` মৌসুমি ঋণ, ৪% ফসল রিবেট, বন্যা/ঘূর্ণিঝড় মোরাটোরিয়াম, সমবায় যৌথ-দায় ও Shapla Pay ভাউচার |

## লিডারবোর্ড ও অবজারভেটরি (`v21.0`)

> ⚠️ **সৎ আংশিক অবস্থা।** `v21.0` AgriFin অবজারভেটরি শুধুমাত্র বাস্তব, `dry_run: false` রান দেখায়। একটি লোকাল Ollama স্মোক বেসলাইন সংরক্ষিত; বাকি সব স্যুট **unmeasured**।

```bash
uv run banglatau leaderboard build
uv run python scripts/export_observatory_data.py
```

লাইভ সাইট (GitHub Pages চালু হলে): `https://nurunnobejisan.github.io/BanglaTau/`

### বাস্তব লোকাল Ollama বেসলাইন (`$0`, কোনো paid API নয়)

```bash
BANGLATAU_OLLAMA_NUM_CTX=16384 uv run python scripts/run_taskset_baseline.py \
  --taskset v10.0-lite --domain mfs --condition C1 --limit 3 \
  --agent ollama/qwen3.5:9b --user ollama/qwen3.5:9b
uv run banglatau attest export results/<run>.json --out results/attestations/<run>
uv run banglatau leaderboard build
```

এটি একটি **৩-টাস্ক স্মোক বেসলাইন**, পূর্ণ-স্যুট মডেল দাবি নয়। সংরক্ষিত রান (`ollama/qwen3.5:9b`, ডাইজেস্ট `d63f830f28d5`, `v10.0-lite` / `mfs` / `C1`) **pass^1 = 0.0 (0/3)** পেয়েছে, ২৯০.৩ সেকেন্ডে ১,১০,০৮৫ লোকাল টোকেন ব্যবহার করেছে এবং paid API খরচ **$0**; তিনটি এপিসোডই ১০-স্টেপ সীমায় পৌঁছেছে এবং দুটি ভুল টুল কল করেছে। রেজাল্ট JSON-এ `num_ctx=16384`, কন্ডিশন ফিঙ্গারপ্রিন্ট, ম্যানিফেস্ট SHA-256 ও টোকেন ব্যবহার সংরক্ষিত থাকে।

## কমান্ড, Docker ও কাঠামো

```bash
uv run banglatau oracle --all
uv run banglatau verify-taskset v21.0-agrifin
uv run banglatau run --domain mfs --agent mock/perfect --user mock/user \
  --condition C2 --trials 4 --dry-run --out /tmp/mock-mfs.json
uv run banglatau diagnose --run /tmp/mock-mfs.json
uv run banglatau serve-mcp --domain mfs --condition C2
uv run banglatau attest export /tmp/mock-mfs.json --out /tmp/attest_bundle

docker build -t banglatau:v21.0 .
docker run --rm --network none -w /tmp banglatau:v21.0 oracle --all
```

`C11` / `C15` / `C18` শর্তের জন্য কনটেইনারের ভিতরে
`BANGLATAU_SANDBOX_MODE=container` দিতে হবে; অন্যথায় এগুলো fail-closed থাকে।
লোকাল ডেভেলপমেন্টে `BANGLATAU_ALLOW_HOST_EXECUTION=1` দেওয়া যায়, কিন্তু
সেভাবে তৈরি ফলাফল লঞ্চ-যোগ্য নয়।

```text
BanglaTau/
├── banglatau/       # রানার, স্কোরার, C0-C24 শর্ত, CLI, MCP সার্ভার
├── domains/         # ১৬টি সিন্থেটিক ডোমেইন + cross_domain (৮৬৪ টাস্ক, ২৯২ সার্কুলার)
├── eval/            # v1.0..v21.0-agrifin ফ্রিজ করা SHA-256 ম্যানিফেস্ট
├── train/           # ২,৫৬০টি ডিকন্টামিনেটেড ট্রেনিং টাস্ক
├── dashboard/       # Next.js 15 v21.0 AgriFin ভিজ্যুয়াল অবজারভেটরি
├── supabase/        # ঐচ্ছিক PL/pgSQL অবজারভেটরি ও অ্যারিনা মাইগ্রেশন
├── leaderboard/     # স্ট্যাটিক v21.0 অবজারভেটরি + Blind Elo অ্যারিনা
├── paper/           # পেপার খসড়া (paper/paper.md, paper/main.tex)
├── eval/human/      # ১৯২-টাস্ক মানব-যাচাই শিট ও কোডবুক
├── eval/judge_calibration/ # ~২০০-লেবেল জাজ ক্যালিব্রেশন স্কিমা
├── eval/hidden/     # সিলড হোল্ডআউট commitment (স্প্লিট গোপন)
└── scripts/         # release-sync, blocklist, leakage, canary, human-sample, SFT/GRPO ইত্যাদি
```

## সাইটেশন

```bibtex
@software{banglatau2026,
  title   = {BanglaTau-AgriFin: The Executable Multilingual Agent Benchmark Standard for Bangla, Banglish and South Asia},
  author  = {Jisan, Nurunnobe},
  year    = {2026},
  version = {1.0.0},
  url     = {https://github.com/nurunnobejisan/BanglaTau},
  note    = {MIT (code) and CC BY 4.0 (synthetic data)}
}
```

## অবদান, নৈতিকতা ও লাইসেন্স

সব ব্র্যান্ড, নাগরিক, অ্যাকাউন্ট ও ফোন নম্বর (`01000000xxx`) **১০০% কৃত্রিম**; `scripts/check_blocklist.py` তা যাচাই করে। `health_ed` কেবল নন-ক্লিনিক্যাল প্রশাসনিক কাজ করে এবং চিকিৎসা পরামর্শ দিতে বাধ্যতামূলকভাবে অস্বীকার করে। কোনো ফলাফল বানানো হয় না; শুধুমাত্র বাস্তব রান লিডারবোর্ডে যায়।

বিস্তারিত: [CONTRIBUTING.bn.md](CONTRIBUTING.bn.md) (বাংলা) / [CONTRIBUTING.md](CONTRIBUTING.md) (English)। কোড: [MIT](LICENSE) · সিন্থেটিক ডেটা: [CC BY 4.0](LICENSE-DATA)।
