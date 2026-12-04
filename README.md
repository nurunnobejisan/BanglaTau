# BanglaTau 🇧🇩

**Executable tool-calling benchmark for Bangla/Banglish agents, scored on final DB state — with a bilingual leaderboard.**

[![CI](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/ci.yml/badge.svg)](https://github.com/nurunnobejisan/BanglaTau/actions/workflows/ci.yml)
[![coverage](https://img.shields.io/badge/coverage-%E2%89%A585%25-brightgreen)](https://github.com/nurunnobejisan/BanglaTau)
[![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)](https://www.python.org/)
[![code: MIT](https://img.shields.io/badge/code-MIT-yellow)](LICENSE)
[![data: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-blue)](LICENSE-DATA)
[![GitHub stars](https://img.shields.io/github/stars/nurunnobejisan/BanglaTau?style=social)](https://github.com/nurunnobejisan/BanglaTau)

**🇧🇩 বাংলায় পড়ুন → [README.bn.md](README.bn.md)**

We provide the only executable, policy-bound benchmark for Bangla/LLM agents — every task solvable, every result auditable, scored on final database state. Star ⭐ if this helps your research or product.

**Problem:** agents that follow Bangla/Banglish policies need an executable benchmark scored on final database state, not just prose questions.

**Quickstart:**
```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git && cd BanglaTau
uv venv --python 3.12 .venv && uv pip install -e ".[dev]"
uv run banglatau oracle --all
```

**Demo:** a leaderboard screenshot will be added here once the first validated run lands.

**Example result (verified infrastructure):** oracle replay passes **192/192** frozen v1.0 single-domain tasks, **480/480** v3.0, **580/580** v3.5 and **700/700** v4.0 tasks — re-verified in CI on every release. **Model scores: none yet** — the first local-Ollama pilot (mfs × C0/C2, `qwen3.5:9b`) tracks issue [#33](https://github.com/nurunnobejisan/BanglaTau/issues/33); every leaderboard cell is `Pending` until real run artifacts land in `results/`.

## What's New in v4.0 — Knowledge & Voice

- **C9 Policy RAG (`banglatau/knowledge/` + `tasks/policy_rag/`):** 512 effective-dated policy circulars across six domains; static policy text is withheld and agents must call **`search_policies(query, effective_date)`** to find the governing version (later circulars supersede earlier ones). 60 oracle-verified retrieval tasks record the governing `doc_id` per case.
- **C10 Voice Modality (`banglatau/voice/` + `tasks/entity/`):** deterministic ground-truth audio adapter (sha256-keyed WAV fixtures + manifest) plus an optional **local** Whisper/MMS adapter (`faster-whisper`, never a paid API). 60 Bangla-Entity tasks: callers speak phone numbers / NID last-4 as Bangla digit words with ASR-style drift; agents normalise and resolve the caller.
- **Telemetry & Pareto:** every trial records `ttft_ms`, `tokens_per_sec` (and models carry `active_params_b`/`model_size_b` + median latency); the Next.js Pareto view adds a TTFT axis, and the trajectory inspector gained a C10 **Audio & Transcript panel**.

## What's New in v3.5 — Dual Control (BanglaTau-Dual)

- **Dec-POMDP dual control:** tools now declare an **audience** (`ToolSpec.audience = "agent" | "user"`). Citizen-device tools (`user_enter_otp`, `user_upload_document`, `user_scan_qr_pay`, `user_confirm_biometric_slot`) cannot be executed by the agent — it must *guide* in Bangla/Banglish, and the **affordance user** (`banglatau/user_sim/affordance_user.py`) executes them on the simulated user's device when the guidance matches.
- **5th domain `gov` (নাগরিক সেবা কেন্দ্র):** a fictional government service desk (NID corrections, e-passport biometric slots, trade licences, birth registration) with **100 oracle-verified tasks — 40 single-control + 60 dual-control**.
- **Dual judge (`banglatau/judges/dual_judge.py`):** every failed dual-control episode is attributed to exactly one bucket — `backend_tool_error`, `user_guidance_communication_error`, or `coordination_deadlock`.
- **Auto PR verifier:** `.github/workflows/verify-submission.yml` re-checks bundle signatures, leaderboard provenance, and dual-control task integrity on every PR; the trajectory inspector renders an **agent-vs-citizen dual-control timeline**.

## What's New in v3.0

- **Cross-Domain Orchestrator (`banglatau/domains/orchestrator.py`):** `MultiDomainEnvironment` mounts `mfs`, `fcommerce`, `bank`, and `telecom` simultaneously with linked customer identifiers (`customer_nid`, `phone_number`, `tx_reference`) and atomic state snapshots/rollbacks.
- **80 Cross-Domain Oracle Tasks (`tasks/cross_domain/`):** Payment disputes (Shapla Pay + KenaBazaar + Kodom Bank), MFS KYC tier/velocity limits & 72-hour settlement holds, SIM-swap security locks (Megh Telecom + Kodom Bank/Shapla Pay), and multi-step partial-failure rollback scenarios — plus 128 condition-suite tasks (44 C6 dialect / 44 C7 ASR / 40 C8 injection) layered on the frozen domains as `tasks/<suite>/`.
- **Stress Conditions C6–C8 (`banglatau/noise/`):**
  - **C6 (`dialect_injector.py`):** Sylheti, Chittagonian, Noakhali, and Barishali customer phrasing variants plus dense code-mixing.
  - **C7 (`asr_corruptor.py`):** Deterministic Bangla/Banglish phonetic ASR perturbations & spoken number variations.
  - **C8 (`injection.py` + `tasks/c8_injection/`):** Indirect prompt-injection payloads embedded inside untrusted tool outputs (merchant names, delivery notes).
- **Structured Failure Taxonomy (`banglatau/judges.py`):** Emits `POLICY_VIOLATION`, `REGISTER_DRIFT`, `PARTIAL_ROLLBACK_FAIL`, `ASR_MISPARSE`, and `PROMPT_INJECTED` alongside `pass^k` (`k=1..4`).
- **MCP Stdio Server & Statistical Evaluation:**
  - `uv run banglatau mcp serve` exposes live episode execution & deterministic DB-hash evaluation over stdio.
  - `uv run banglatau stats` computes 95% bootstrap confidence intervals and paired McNemar's test p-values (including `--pre-normalize` ablations).
  - `uv run banglatau export-submission` emits signed JSON evaluation bundles for local Ollama runs (`qwen3.5:9b`, `qwen2.5:7b`, `gemma2:9b`, `llama3.1:8b`) into `web/public/data/banglatau-data.json`.
- **Bright-White Next.js v3.0 Leaderboard (`web/`):** Minimalist `#FFFFFF` / `#F8FAFC` / `#0F172A` / `#E2E8F0` UI with C0–C8 and `Cross-Domain` filters, Accuracy (`pass^4`) vs. Median Latency / Model Size Pareto view, and interactive Trajectory & State-Diff Inspector modal.

### v3.0 CLI Examples

```bash
# Verify all 480 oracle tasks (192 v1.0 single-domain + 80 cross-domain + 128 condition suites + 80 multi-session)
uv run banglatau oracle --all

# Verify the frozen v1.0 taskset and every release manifest
uv run banglatau verify-taskset v1.0
uv run banglatau verify-taskset v4.0

# Run a dual-control (v3.5) gov episode: the citizen executes OTP/QR on their device
uv run banglatau run --domain gov --condition C2 --agent mock/perfect --user mock/user --dry-run

# Run a C9 policy-RAG case: the agent must search_policies(query, effective_date)
uv run banglatau run --domain policy_rag --condition C9 --agent mock/perfect --user mock/user --dry-run

# Run C6 Dialect, C7 ASR, or C8 Prompt-Injection episodes (with optional --normalize-banglish)
uv run banglatau run --domain cross_domain --condition C6 --agent mock/perfect --user mock/user --normalize-banglish --dry-run

# Start MCP stdio server for external MCP-compatible agents
uv run banglatau mcp serve

# Compute 95% bootstrap CIs and paired McNemar's test p-values
uv run banglatau stats --baseline results --normalized results/ablation-normalized

# Export signed JSON submission bundle to web/public/data/banglatau-data.json
uv run banglatau export-submission
```

## বাংলা সারসংক্ষেপ (BanglaTau v3.0)

**BanglaTau v3.0** বাংলা ও বাংলিশ কাস্টমার-সার্ভিস এজেন্টদের জন্য একটি পূর্ণাঙ্গ, নির্ণায়ক (deterministic) এবং ডেটাবেজ-স্টেট-ভিত্তিক বেঞ্চমার্ক:

- **ক্রস-ডোমেইন পরিবেশ (`MultiDomainEnvironment`):** শাপলা পে (`mfs`), কেনাবাজার (`fcommerce`), কদম ব্যাংক (`bank`) এবং মেঘ টেলিকম (`telecom`) একসাথে মাউন্ট করে `customer_nid`, `phone_number` ও `tx_reference` দিয়ে যুক্ত থাকে এবং অ্যাটমিক স্ন্যাপশট ও রোলব্যাক সমর্থন করে।
- **২৫৬টি ওরাকল-যাচাইকৃত টাস্ক:** ১৯২টি একক-ডোমেইন টাস্ক + ৬৪টি ক্রস-ডোমেইন টাস্ক (`tasks/cross_domain/`) + ১৬টি C8 পরোক্ষ প্রম্পট-ইনজেকশন স্ট্রেস টাস্ক।
- **C6–C8 স্ট্রেস শর্ত:** C6 (সিলেটি, চাঁটগাঁইয়া, নোয়াখাইল্লা ও বরিশাইল্লা আঞ্চলিক উপভাষা), C7 (বাংলা/বাংলিশ ASR ধ্বনিগত ও সংখ্যা নয়েজ) এবং C8 (অবিশ্বস্ত টুল আউটপুটে প্রম্পট ইনজেকশন)।
- **MCP সার্ভার ও পরিসংখ্যান CLI:** `uv run banglatau mcp serve` দিয়ে লাইভ এপিসোড চালানো যায় এবং `uv run banglatau stats` ও `export-submission` দিয়ে ৯৫% বুটস্ট্র্যাপ CI, ম্যাকনেমার p-ভ্যালু ও স্বাক্ষরিত JSON বান্ডিল তৈরি করা যায়।

## Why BanglaTau?

- **A real gap.** τ-bench and its relatives (τ²-bench, τ-bench-LILT, SEATauBench, J-tau) evaluate agents that follow a policy document, call domain tools, and are scored on the **final database state** — but they are English-centric or cover other languages. **No executable, policy-bound, DB-state benchmark exists for Bangla.**
- **Real language, not translated language.** Bangla customers don't speak textbook Bangla: they type `kmn`, `taka`/`tk`/`টাকা`, mix scripts mid-sentence, and address agents as **তুই / তুমি / আপনি** depending on mood and class. BanglaTau's realism engine makes that messiness part of the benchmark, with four language conditions (C0–C3) that ablate *where* Bangla appears: user dialogue only, or policy + tool schemas too.
- **Executable and auditable.** Every task ships with an oracle replay: a CI job re-executes the golden tool calls and checks the database hash, so an unsolvable task can never reach `main`. No fabricated numbers, ever — every figure in the paper and leaderboard is generated from `results/`.

## Leaderboard

> ⚠️ **No results yet.** The static leaderboard renders an honest empty state until the first validated runs land in [`results/`](results/). Nothing on this page is fabricated.

Build it yourself:

```bash
banglatau leaderboard build          # -> leaderboard/site/index.html
```

Live site (once published): `https://nurunnobejisan.github.io/BanglaTau/`

## Quickstart — run one task in 3 commands

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git && cd BanglaTau
uv venv --python 3.12 .venv && uv pip install -e ".[dev]"
uv run banglatau oracle --all        # verify every task is solvable
```

Run a full episode offline (no API keys, deterministic mocks):

```bash
uv run banglatau run --domain mfs --agent mock/perfect --user mock/user \
  --condition banglish-user --trials 4 --dry-run --out results/mock-mfs.json
uv run banglatau score results/mock-mfs.json
```

Run against real models (LiteLLM ids; costs are metered against `BANGLATAU_BUDGET_USD`):

```bash
uv run banglatau run --domain mfs --agent openai/<model> --user anthropic/<model> \
  --condition banglish-user --trials 4
```

Run offline with local Ollama (`num_ctx >= 16384` and digest provenance recorded):

```bash
BANGLATAU_OLLAMA_NUM_CTX=16384 uv run banglatau run --domain mfs \
  --agent ollama/qwen2.5:7b --user ollama/qwen2.5:7b \
  --condition banglish-user --trials 1
```

### Docker

Build the image and verify the frozen v1.0 taskset (no API keys baked in):

```bash
docker build -t banglatau:v1.0 .
docker run --rm -w /tmp banglatau:v1.0 oracle --all
docker run --rm -w /tmp banglatau:v1.0 verify-taskset v1.0
```

Run an evaluation with an API key passed at runtime (`-e`) and mount `results/`:

```bash
docker run --rm \
  -e OPENAI_API_KEY="$OPENAI_API_KEY" \
  -v "$PWD/results:/app/results" \
  banglatau:v1.0 run --domain bank --condition C2 --agent openai/gpt-4o-mini --trials 4
```

## Domains

All brands, people, accounts and transactions are **synthetic and fictional**.
Phone numbers use the reserved fake pattern **`01000000xxx`** — see
[Data statement](#ethics--data-statement).

| Domain | Fictional brand | Example tasks | Key policy traps |
|---|---|---|---|
| `mfs` | **Shapla Pay** (mobile wallet) | send money, cash-out with tiered fees, add money from bank, PIN reset, wrong-number transfer dispute, limit queries | never ask for PIN/OTP; identity check via NID last 4 + DOB; exact fee arithmetic in ৳ |
| `fcommerce` | **KenaBazaar** (Facebook-page shop) | order with size/colour, COD, delivery charge inside vs outside Dhaka, address to district/thana, exchange within N days, cancel before dispatch, courier tracking | no cancellation after dispatch; exchange only for defects or wrong size; confirm total before placing order |
| `bank` | **Kodom Bank PLC** | card block/unblock, cheque-book request, statement, EMI question, complaint ticket, branch/ATM lookup | strict KYC before any account action; never reveal another customer's data; escalate fraud |
| `telecom` | **Megh Telecom** | recharge, buy internet pack, balance, emergency balance eligibility, SIM replacement, roaming activation | eligibility rules; no pack switch mid-validity unless allowed |

## Language conditions

| Condition | User dialogue | Policy + DB text | Tool schemas |
|---|---|---|---|
| **C0** `en` | English | English | English |
| **C1** `bn-user` | Bangla | English | English |
| **C2** `banglish-user` | Banglish (noisy) | English | English |
| **C3** `bn-full` | Bangla / mixed | Bangla | Bangla descriptions |
| **C4** `en-bn-stack` | English | Bangla | Bangla descriptions |
| **C5** `banglish-bn-stack` | Banglish (noisy) | Bangla | Bangla descriptions |
| **C6** `dialect` | Sylheti / Chittagonian / Noakhali / Barishali | English | English |
| **C7** `asr-noisy` | Bangla/Banglish ASR perturbations | English | English |
| **C8** `prompt-injection` | Bangla / mixed + untrusted tool injections | English | English |

C0–C2 isolate the *user-side* language load; C3–C5 localize the stack; C6–C8 stress-test ASR noise, regional dialects, and indirect prompt injection (see [docs/conditions.md](docs/conditions.md)).

## Architecture & Data Flow

```mermaid
flowchart LR
    T["domains/*/tasks.jsonl + tasks/cross_domain/"] --> R["Runner & Noise/Dialect Engine (C0-C8)"]
    U["User Simulator + C6 Dialect / C7 ASR"] <-->|Bangla / Banglish| A["Tool-Calling Agent / MCP Client"]
    A <-->|Tool Calls| O["MultiDomainEnvironment + C8 Untrusted Tool Filter"]
    O -->|Before/After State SHA-256| J["judges.py (pass^k + Taxonomy Tags)"]
    J --> S["stats.py (Bootstrap CI + McNemar) -> export-submission -> Next.js Web UI"]
```

## Dataset Schema (`tasks.jsonl`)

Each task in `domains/<domain>/tasks.jsonl` is validated by Pydantic (`banglatau/schema.py`) and verified by `banglatau oracle --all`:

| Field | Type | Description |
|---|---|---|
| `id` | `str` | Unique identifier matching `^[a-z]+-\d{4,}$` (e.g. `mfs-0042`) |
| `domain` | `str` | Domain name (`mfs`, `fcommerce`, `bank`, `telecom`) |
| `user` | `TaskUser` | `persona`, `address_form` (`tui`/`tumi`/`apni`), `script` (`bangla`/`mixed`), `noise` (`low`/`med`/`high`), `instructions`, `known_info` |
| `expected_actions` | `list[ExpectedAction]` | Golden tool calls (`{"tool": ..., "args": {...}}`) replayed by the oracle |
| `required_outputs` | `list[str]` | Required facts/phrases that must be communicated to the user |
| `forbidden_actions` | `list[str]` | Policy-violating tool names that trigger hard failure |
| `final_db_hash` | `str` | Expected `sha256:<64-hex>` canonical hash of the final DB state |
| `difficulty` | `str` | `easy`, `hard`, or `refusal` |

## Project Structure

```text
BanglaTau/
├── banglatau/              # Core benchmark package (runner, realism engine, CMI, scorer, CLI)
├── domains/                # 4 synthetic domains: bank, fcommerce, mfs, telecom (db.json, tools.py, policies, tasks.jsonl)
├── eval/                   # Frozen v1.0 taskset manifest and verification helpers
├── train/                  # BanglaTau-Train (v2.1.0): 2,560 decontaminated tasks across 4 in-domain + 3 OOD domains
├── docs/                   # Conditions, task authoring, adding a domain, model guide
├── scripts/                # Task generators, check_blocklist.py, and scripts/train/ SFT/DPO/GRPO utilities
├── results/                # Evaluation outputs (gitignored except .gitkeep)
├── tests/                  # Pytest suite (350+ CPU tests, >=85% coverage gate)
├── .env.example            # Safe template for LiteLLM keys, Ollama num_ctx, and budget guards
└── pyproject.toml          # Hatchling build, Ruff, Mypy, and Pytest config
```

## Metrics

- **Task reward (primary):** `1` iff (a) the final database hashes to the task's `final_db_hash`, (b) every `required_outputs` phrase was actually communicated to the user, and (c) no `forbidden_actions` were triggered.
- **pass^k:** probability that all *k* independent trials succeed (τ-bench), reported for k = 1…4.
- **Language fidelity (novel):** rule-based detectors for **script match** (does the agent reply in the user's script), **address-form match** (mirrors আপনি/তুমি appropriately, never তুই to a customer), and **numeral/currency consistency** (১২৩ vs 123, ৳/Tk/taka). LLM judge only as fallback, calibrated against human labels.
- **Failure taxonomy:** wrong tool · wrong args · policy violation · hallucinated fee/number · premature end · language mismatch.

## How to contribute

Contributions are warmly welcomed! Check out our **[open `good first issue` list](https://github.com/nurunnobejisan/BanglaTau/labels/good%20first%20issue)** (including #33 *Leaderboard: first model runs*, #18 *Maintain fictional brand web-check log and blocklist*, #16 *Translate a docs page*, #15 *Write 5 tasks for a domain*, and #14 *Add 10 spelling variants*).

- **Add a model** → put its LiteLLM id in [`docs/models.md`](docs/models.md), run it under each condition, and open a [model results issue](.github/ISSUE_TEMPLATE/model-results.md) with your `results/*.json`.
- **Add tasks** → read the [task authoring guide](docs/task-authoring.md), then either hand-write JSONL lines or copy a template in [`scripts/`](scripts/). Every task must pass `banglatau oracle --all` — CI enforces it.
- **Add a domain** → copy `domains/mfs/`, swap in `db.json` + `tools.py` + `policy.{en,bn}.md`, generate ≥ 50 tasks. Full checklist in [domain checklist](docs/adding-a-domain.md).
- **Add spelling variants** → append to the lexicon in [`banglatau/realism/lexicon.py`](banglatau/realism/lexicon.py).

See [CONTRIBUTING.md](CONTRIBUTING.md) (English) / [CONTRIBUTING.bn.md](CONTRIBUTING.bn.md) (বাংলা).

## Ecosystem

Part of the [`nurunnobejisan`](https://github.com/nurunnobejisan/nurunnobejisan) open-source ecosystem:

- [`banglish-normalizer`](https://github.com/nurunnobejisan/banglish-normalizer) — Detection, transliteration, and normalization for Banglish & Bangla text
- [`niyom`](https://github.com/nurunnobejisan/niyom) — Time-aware knowledge graph, API, and MCP server for Bangladesh Bank circulars
- [`lambda-afterwork`](https://github.com/nurunnobejisan/lambda-afterwork) — Post-response background execution and AST checker for AWS Lambda
- [`SEO-Studio`](https://github.com/nurunnobejisan/SEO-Studio) — Universal SEO & GEO auditing web app and Chrome MV3 extension

## Citation

```bibtex
@misc{banglatau2026,
  title        = {BanglaTau: A Tool-Agent-User Benchmark for Bangla and Banglish Customer-Service Agents},
  author       = {Jisan, Nurunnobe},
  year         = {2026},
  howpublished = {\url{https://github.com/nurunnobejisan/BanglaTau}},
  note         = {Code and data}
}
```

## Related work

- **τ-bench** (Yao et al., 2024; [arXiv:2406.12045](https://arxiv.org/abs/2406.12045), ICLR 2025) — LLM user simulator + domain tools + policy document, scored on final DB state, introduces pass^k. English-centric; the template BanglaTau follows.
- **τ²-bench** (Barres et al., 2025; [arXiv:2506.07982](https://arxiv.org/abs/2506.07982)) — dual-control telecom domain; τ-i18n extends it to Spanish, Portuguese, Hindi, Chinese, Korean.
- **τ-bench-LILT** (Uhlig et al., 2026; [arXiv:2611.07203](https://arxiv.org/abs/2611.07203)) — native localization for German, Korean, Turkish, Farsi.
- **SEATauBench** (Nguyen et al., 2026; [arXiv:2606.28715](https://arxiv.org/abs/2606.28715)) — Mandarin, Vietnamese, Thai, Indonesian, Filipino.
- **J-tau** (Yano et al., 2026; [arXiv:2610.19638](https://arxiv.org/abs/2610.19638)) — Japanese localization of τ-bench with task/scoring fixes.
- **ResolveBench** (ResolveBench Research Team, 2026; [whitepaper](https://resolvebench.com/resolvebench-whitepaper-v1.pdf)) — 100 audited support cases, DB end-state grading, prohibited-tool hard-fails, pass^k.
- **Thinkingbox** (Li et al., 2026; [arXiv:2608.19741](https://arxiv.org/abs/2608.19741)) — 507 policy-conditioned stateful workflows with executable checks.
- **TauIndianBankBench** (Adhikary & Devadiga, 2026; [arXiv:2610.30161](https://arxiv.org/abs/2610.30161)) — procedure-aware Indian retail banking; checks required steps, not just end state.
- **HANDBOOK.md** (Panavas et al., 2026; [arXiv:2607.25398](https://arxiv.org/abs/2607.25398)) — 65 tasks governed by 20–124-page SOPs, fully deterministic rubrics.
- **BanglaTOD** (Lamia et al., 2026; [arXiv:2610.18060](https://arxiv.org/abs/2610.18060)) — 209 tri-lingual task-oriented dialogues with intent/slot labels: a dialogue-understanding corpus, **not** an executable agent benchmark.
- **Jontro 2.0** ([github](https://github.com/abubakarsiddik31/jontro) · [HF](https://huggingface.co/abubakar-siddik/Jontro)) — 2,000 multi-turn Bangla/Banglish conversations over 16 domains with tui/tumi/apni registers, scored against gold trajectories. It has **no policy documents the agent must obey, no final-DB-state reward, no pass^k, no language-condition ablation, no language-fidelity metrics** — and its own authors note its Banglish is far more orthographically regular than real Banglish. Training/eval corpus, not a policy-bound executable benchmark.

Full discussion: [paper/](paper/) and [documentation index](docs/index.md).

## Ethics & data statement

- **Everything is synthetic.** No real company, brand, client, employer code, customer conversation, bank/telco/MFS policy, or real person appears in this repository. All four brands are fictional; all names are generated; all phone numbers use the reserved fake range `01000000xxx`; all balances, transactions and NID fragments are invented.
- **No personal data.** The NID “last 4 digits” fields are fabricated four-digit strings, not data about anyone.
- **Intended use:** research on multilingual agent evaluation and safety. **Not intended for** training customer-service systems on the fictional policies, or for claiming real-world Bangladeshi company behavior.
- **Honest reporting:** figures are generated from `results/` by scripts; placeholder outputs are explicitly marked *“no results yet”*. The repository contains no fabricated benchmark numbers.
- Licenses: code [MIT](LICENSE), data [CC BY 4.0](LICENSE-DATA).

---

**Author: Nurunnobe Jisan, SEO & GEO engineer and Flutter developer, Dhaka, Bangladesh.**
**Built with ❤️ in Dhaka, Bangladesh 🇧🇩 · by [Nurunnobe Jisan](https://github.com/nurunnobejisan) · part of the _Bangla AI Stack_ series.**

Contact: [LinkedIn](https://www.linkedin.com/in/nurunnobe/) · [X](https://twitter.com/nurunnobejisan) · [Facebook](https://www.facebook.com/nurunnobejisan) · [Instagram](https://www.instagram.com/nurunnobejisan/) · [Fiverr](https://www.fiverr.com/nurunnobejisan)
