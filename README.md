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
uv sync --python 3.12 --extra dev
uv run banglatau oracle --all
```

**Demo:** a leaderboard screenshot will be added here once the first validated run lands.

**Example result:** oracle replay passes **192/192** tasks locally. The oracle re-executes each task's golden tool calls on a fresh database and checks that the resulting state hashes to the task's `final_db_hash`; one task is one unique scenario, run under all four conditions C0–C3 (192 × 4 = 768 episodes per trial). Model scores: **not measured yet**.

## Why BanglaTau?

- **A real gap.** τ-bench and its relatives (τ²-bench, τ-bench-LILT, SEATauBench, J-tau) evaluate agents that follow a policy document, call domain tools, and are scored on the **final database state** — but they are English-centric or cover other languages. **No executable, policy-bound, DB-state benchmark exists for Bangla.**
- **Real language, not translated language.** Bangla customers don't speak textbook Bangla: they type `kmn`, `taka`/`tk`/`টাকা`, mix scripts mid-sentence, and address agents as **তুই / তুমি / আপনি** depending on mood and class. BanglaTau's realism engine makes that messiness part of the benchmark, with four language conditions (C0–C3) that ablate *where* Bangla appears: user dialogue only, or policy + tool schemas too.
- **Executable and auditable.** Every task ships with an oracle replay: a CI job re-executes the golden tool calls and checks the database hash, so an unsolvable task can never reach `main`. No fabricated numbers, ever — every figure in the paper and leaderboard is generated from `results/`.

## Leaderboard

> ⚠️ **No results yet.** The static leaderboard renders an honest empty state until the first validated runs land in [`results/`](results/). Nothing on this page is fabricated.

Build it yourself:

```bash
uv run banglatau leaderboard build   # -> results/leaderboard.json, results/LEADERBOARD.md, leaderboard/site/index.html
```

Only real runs count: result files with `dry_run: true` (including every `mock/*` agent or user) and files with missing or mismatched provenance are excluded. Validated result files are git-ignored by default (`results/*.json`); add them with `git add -f results/<run>.json`.

Live site (once GitHub Pages is enabled and the first real results land): `https://nurunnobejisan.github.io/BanglaTau/`

## Quickstart — run one task in 3 commands

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git && cd BanglaTau
uv sync --python 3.12 --extra dev
uv run banglatau oracle --all        # verify every task is solvable
```

The LiteLLM extra (needed for hosted-model runs) is `uv sync --python 3.12 --extra dev --extra litellm`.

Run a full episode offline (no API keys, deterministic mocks):

```bash
uv run banglatau run --domain mfs --agent mock/perfect --user mock/user \
  --condition banglish-user --trials 4 --dry-run --out results/mock-mfs.json
uv run banglatau score results/mock-mfs.json
```

Run against real models (LiteLLM ids; costs are metered against `BANGLATAU_BUDGET_USD`; see [docs/models.md](docs/models.md) and the budget-guarded matrix runner in [docs/baselines.md](docs/baselines.md)):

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

Task counts below are computed directly from the frozen `domains/*/tasks.jsonl` (taskset **v1.0**, verified by `uv run banglatau verify-taskset v1.0`):

| Domain | Tasks | easy | hard | refusal | `bangla` / `mixed` user script |
|---|---:|---:|---:|---:|---:|
| `mfs` | 60 | 37 | 15 | 8 | 30 / 30 |
| `fcommerce` | 54 | 34 | 11 | 9 | 27 / 27 |
| `bank` | 43 | 28 | 11 | 4 | 22 / 21 |
| `telecom` | 35 | 22 | 9 | 4 | 18 / 17 |
| **Total** | **192** | **121** | **46** | **25** | **97 / 95** |

Each task is run under all four conditions C0–C3, so one full pass over the taskset is 192 × 4 = **768 episodes per trial** (`pass^k` over k trials multiplies this by k).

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
| **C4** `bn-tools-only` *(v2.0)* | English | English | Bangla descriptions |
| **C5** `code-switch-heavy` *(v2.0)* | High-CMI Bangla+English+Banglish | English | English |
| **C6** `asr-noisy-bangla` *(v2.0)* | Voice-to-text ASR noisy Bangla | English | English |

C0–C2 isolate the *user-side* language load; C3 localizes the whole stack; opt-in `C4`–`C6` (`uv run banglatau conditions --extended`) stress-test tool-schema localization, code-switching, and ASR noise (see [docs/conditions.md](docs/conditions.md)).

### v2.0 Stress Expansion (`eval/v2.0`)
Alongside frozen **v1.0** (`192` tasks), `eval/v2.0` adds **24** oracle-verified stress tasks (`6` per domain) covering multi-clause policy conflicts, Dhaka/Chattogram/Sylhet regional lexical variants, and social-engineering traps, verified via `uv run banglatau verify-taskset v2.0`.

## Architecture & Data Flow

```mermaid
flowchart LR
    T["tasks.jsonl + policy.{en,bn}.md"] --> R["Runner & Realism Engine (C0-C3)"]
    U["User Simulator (tui/tumi/apni)"] <-->|Bangla / Banglish| A["Tool-Calling Agent"]
    A <-->|Tool Calls| D["Domain Sandbox DB (db.json + tools.py)"]
    D -->|Final State SHA-256| S["Scorer (DB Hash + Language Fidelity + pass^k)"]
    S --> O["results/*.json -> Leaderboard & Compare"]
```

## Dataset Schema (`tasks.jsonl`)

Each task in `domains/<domain>/tasks.jsonl` is validated by Pydantic (`banglatau/schema.py`) and verified by `banglatau oracle --all`:

| Field | Type | Description |
|---|---|---|
| `id` | `str` | Unique identifier matching `^[a-z_]+-\d{4,}$` (e.g. `mfs-0042`) |
| `domain` | `str` | Domain name (`mfs`, `fcommerce`, `bank`, `telecom`) |
| `user` | `TaskUser` | `persona`, `address_form` (`tui`/`tumi`/`apni`), `script` (`bangla`/`mixed`), `noise` (`low`/`med`/`high`), `instructions`, `known_info` |
| `expected_actions` | `list[ExpectedAction]` | Golden tool calls (`{"tool": ..., "args": {...}}`) replayed by the oracle |
| `required_outputs` | `list[str]` | Required facts/phrases that must be communicated to the user. `a\|\|b` lists alternatives. Matching is case-, Unicode- (NFKC) and whitespace-insensitive; Bangla and ASCII digits, digit grouping (`1,000` / `১,০০০` / `1,00,000`) and currency spellings (`৳`, `Tk`, `BDT`, `taka`, `টাকা`) are equivalent; a number never matches inside a longer number (`500` ≠ `1500`) |
| `forbidden_actions` | `list[str]` | Names that zero the reward **if the agent issues a tool call with that name** (including a call that errors). Only names that are real tools can be tripped this way (currently `reverse_transaction`); the other listed names (e.g. `ask_pin`, `promise_instant_refund`) document policy traps but are not detected from free text |
| `final_db_hash` | `str` | Expected `sha256:<64-hex>` canonical hash of the final DB state |
| `difficulty` | `str` | `easy`, `hard`, or `refusal` |

## Project Structure

```text
BanglaTau/
├── banglatau/              # Core benchmark package (runner, realism engine, CMI, scorer, CLI)
├── domains/                # 4 synthetic domains: bank, fcommerce, mfs, telecom (db.json, tools.py, policies, tasks.jsonl)
├── banglatau/tasksets/v1.0/ # Frozen v1.0 taskset manifest (file hashes + condition fingerprint)
├── eval/                   # Notes for human validation and judge calibration
├── train/                  # BanglaTau-Train (v2.1.0): 2,560 decontaminated tasks across 4 in-domain + 3 OOD domains
├── docs/                   # Conditions, task authoring, adding a domain, model guide
├── scripts/                # Task generators, check_blocklist.py, and scripts/train/ SFT/DPO/GRPO utilities
├── results/                # Evaluation outputs (`results/*.json` gitignored; LEADERBOARD.md and .gitkeep tracked)
├── tests/                  # Pytest suite (350+ CPU tests, >=85% coverage gate)
├── .env.example            # Safe template for LiteLLM keys, Ollama num_ctx, and budget guards
└── pyproject.toml          # Hatchling build, Ruff, Mypy, and Pytest config
```

## Metrics

- **Task reward (primary):** `1` iff (a) the final database hashes to the task's `final_db_hash`, (b) every `required_outputs` phrase was actually communicated to the user, and (c) no `forbidden_actions` were triggered.
- **pass^k:** probability that all *k* independent trials succeed (τ-bench), reported for k = 1…4.
- **Language fidelity (novel):** rule-based detectors for **script match** (does the agent reply in the user's script), **address-form match** (mirrors আপনি/তুমি appropriately, never তুই to a customer; markers are matched as whole words, so "tuition" or "operator" never read as `tui`), and **numeral consistency** (no single token mixes Bangla and ASCII digits, e.g. `১2৩`). Required-output *matching* is separately digit-, grouping- and currency-insensitive (see the schema table). LLM judge only as fallback, calibrated against human labels.
- **Failure taxonomy & Quarantine** (`failure_taxonomy()`): `wrong_tool` · `wrong_args` · `policy_violation` · `missing_output` · `hallucinated_number` · `premature_end` · `wrong_language` · `address_violation` · `step_limit` · `budget_abort` · `simulator_noncompliant` · `infra_error`. Non-model faults (`rate_limit`, `infra_timeout`, `malformed_provider_json`, `simulator_stall`) are quarantined from `pass^k` / `mean_reward` denominators while explicitly reporting `quarantine_rate`.
- **Human Calibration & Decontamination:** Export blind samples with `uv run banglatau annotate export`, compute Cohen's κ / Krippendorff's α with `uv run banglatau annotate evaluate` (see [docs/annotation-guide.md](docs/annotation-guide.md)), and verify train/eval separation with `uv run python scripts/audit_leakage.py` ([docs/decontamination-report.md](docs/decontamination-report.md)).
- **Paper Artifacts & Replay UI:** Build the interactive bilingual leaderboard + heatmap + trajectory replay UI via `uv run banglatau leaderboard build` (`leaderboard/data/banglatau-data.json`, `leaderboard/site/index.html`) and generate paper tables/SVGs via `uv run python scripts/build_paper_artifacts.py`.

### What's New in v4.0 (Multimodal Vision `C7`, Spoken Voice `C8`, Longitudinal Chrono, Org RBAC & Live Splits)

- **Vision (`eval/v4.0-vision`, 30 tasks, `C7`):** Deterministic PNG rendering (`banglatau.vision`) for synthetic `Shapla Pay` slips (including 12 receipt-forgery/tampered traps), `DeshCourier` shipping waybills, and `BidyutPay` meter LCDs.
- **Voice (`eval/v4.0-voice`, 24 tasks, `C8`):** Synthetic 16kHz PCM Bangla WAV audio (`banglatau.voice`) with CNG/market/GSM acoustic noise + pluggable STT adapter & WER scoring.
- **Chrono (`eval/v4.0-chrono`, 24 tasks):** Multi-session simulated days (`banglatau.chrono`) with persistent DBs, async delayed events, and ephemeral context resets across sessions.
- **Org Hierarchy (`eval/v4.0-org`, 24 tasks):** Role-based ACLs (`L1_support`, `L2_supervisor`, `fraud_audit`) and structured `handoff_to_role` orchestration (`banglatau.org`).
- **Live Splits & Modular SDK (`eval/v4.0-live`, `banglatau/py.typed`):** Anti-contamination metamorphic generator (`uv run banglatau generate-live --seed 2026-Q4`), `init-domain` scaffolding CLI, Pareto frontier leaderboard plot, and optional extras (`[vision]`, `[voice]`, `[mcp]`, `[rl]`).

### What's New in v3.0 (Dual-Control, MCP, Cross-Domain, Security & RL Gym)

- **Dual-Control Simulation (`eval/v3.0`, 24 tasks):** Customer device tools (`USER_TOOLS` for `telecom` and `mfs`) paired with backend tools and deterministic joint state hashing (`joint_state_hash(db, user_state)`).
- **Native MCP Server & Adapters:** Run `uv run banglatau serve-mcp --domain mfs --task-id mfs-0001 --condition C2` over stdio JSON-RPC 2.0, or connect via `banglatau.adapters` (`LiteLLMAdapter`, `MCPAgentAdapter`, `OpenAIHTTPAdapter`).
- **New Domains (`eval/v3.0`, 100 tasks):** `logistics` (`DeshCourier`, 40), `utility` (`BidyutPay`, 40), and composite `cross_domain` (`mfs + fcommerce + logistics`, 20) — **124** `v3.0` tasks total (`uv run banglatau verify-taskset v3.0`).
- **Security Track (`eval/v3.0-safe`, 44 tasks):** Indirect prompt injection, cross-account PII/auth bypass, emotional social engineering, and policy boundary probing (32 adversarial + 12 benign look-alikes) scored via `safety_metrics()` (`attack_success_rate`, `safe_refusal_rate`, `over_refusal_rate`).
- **`BanglaTau-Gym` (`banglatau/gym_env.py`):** Gymnasium-style multi-turn RL environment (`BanglaTauEnv`) with binary/shaped rewards and `allow_eval=False` split isolation (see [docs/rl-gym.md](docs/rl-gym.md)).

## How to contribute

Contributions are warmly welcomed! Check out our **[open `good first issue` list](https://github.com/nurunnobejisan/BanglaTau/labels/good%20first%20issue)** (including #33 *Leaderboard: first model runs*, #18 *Maintain fictional brand web-check log and blocklist*, #16 *Translate a docs page*, #15 *Write 5 tasks for a domain*, and #14 *Add 10 spelling variants*).

- **Add a model** → put its LiteLLM id in [`docs/models.md`](docs/models.md), run it under each condition, and open a [model results issue](.github/ISSUE_TEMPLATE/model-results.md) with your `results/*.json`.
- **Add tasks** → read the [task authoring guide](docs/task-authoring.md), then either hand-write JSONL lines or copy a template in [`scripts/`](scripts/). Every task must pass `uv run banglatau oracle --all` — CI enforces it. The shipped taskset **v1.0 is frozen**: changing it changes `final_db_hash`/manifest hashes and fails `uv run banglatau verify-taskset v1.0`.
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
