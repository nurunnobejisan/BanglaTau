# BanglaTau — Repository Audit (historical)

> **⚠️ Historical snapshot, not current status.** This audit describes the
> `v0.1.0` tree from 2026-11-29. It is kept for provenance only. Current
> counts, versions, and launch status are in
> [`RELEASE_READINESS.md`](RELEASE_READINESS.md). Do not cite the task counts
> or package tree below as current.
>
> **Generated:** 2026-11-29  
> **Auditor:** automated repo scan (Section 2 of the v1.0 master prompt)  
> **Repo state:** `main` branch, 230 objects, version `0.1.0`

---

## 1. Package Tree

```
BanglaTau/
├─ banglatau/                   # installable Python package (pip install banglatau)
│   ├─ __init__.py              # re-exports Task, TaskUser, ExpectedAction, load_tasks; version = "0.1.0"
│   ├─ agent.py                 # agent adapters: MockAgent, ReActAgent, NativeToolAgent, LiteLLMModel, CachedChatModel
│   ├─ cli.py                   # `banglatau` CLI entry point (oracle, run, conditions, leaderboard …)
│   ├─ conditions.py            # C0–C3 condition definitions + alias resolver
│   ├─ domain_api.py            # ToolSpec dataclass, ToolError, tool registration helpers
│   ├─ domains.py               # Domain loader: wraps db.json + tools.py + policy.*.md + tasks.jsonl
│   ├─ hashing.py               # canonical_json(), db_hash(), verify_hash() – deterministic SHA-256
│   ├─ leaderboard.py           # static HTML leaderboard builder (renders results/*.json → site/index.html)
│   ├─ metrics.py               # pass_hat_k(), script_match(), address_form_match(), numeral_consistency(), Aggregate
│   ├─ oracle.py                # replay() + run_oracle_all(): proves every task is solvable in CI
│   ├─ paths.py                 # repo-root helpers: domains_dir(), results_dir()
│   ├─ runner.py                # run_episode(), run_experiment(), run_trials(); BudgetGuard
│   ├─ schema.py                # Pydantic Task / TaskUser / ExpectedAction models + load_tasks() / validate_tasks()
│   ├─ scoring.py               # score_episode() → ScoreResult; failure_taxonomy(); match_required_outputs()
│   ├─ simulator.py             # LLMUserSimulator, MockUserSimulator; DONE_TOKEN
│   └─ realism/
│       ├─ __init__.py          # re-exports detect_script, address_form_of, RealismProfile
│       ├─ engine.py            # BanglaRealismEngine: respell(), add_noise(), prompt_constraints(), opening()
│       └─ lexicon.py           # LEXICON dict (~200 canonical Banglish words → attested variants)
│
├─ domains/                     # one sub-folder per customer-service domain
│   ├─ bank/                    # Kodom Bank PLC
│   │   ├─ db.json              # initial DB state (accounts, transactions, loans …)
│   │   ├─ policy.en.md         # English policy document (agent context)
│   │   ├─ policy.bn.md         # Bangla policy document (used in C3)
│   │   ├─ tools.py             # tool implementations: get_balance, get_account, list_transactions, get_loan …
│   │   └─ tasks.jsonl          # 60 tasks
│   ├─ fcommerce/               # KenaBazaar (f-commerce)   – 77 tasks
│   ├─ mfs/                     # Shapla Pay (MFS)          – 57 tasks
│   └─ telecom/                 # Megh Telecom              – 57 tasks
│
├─ scripts/                     # offline data utilities (not part of the installed package)
│   ├─ build_bank_db.py         # generate domains/bank/db.json
│   ├─ build_fcommerce_db.py
│   ├─ build_telecom_db.py
│   ├─ gen_bank_tasks.py        # template-based task generator for bank domain
│   ├─ gen_fcommerce_tasks.py
│   ├─ gen_fcommerce_reference.py
│   ├─ gen_mfs_tasks.py
│   ├─ gen_telecom_tasks.py
│   └─ taskgen.py               # shared helpers (ID allocation, hash stamping)
│
├─ tests/                       # pytest suite (target ≥ 85 % coverage)
│   ├─ conftest.py              # shared fixtures (tmp DB copies, mock agents …)
│   ├─ test_agent.py            # agent adapter smoke-tests
│   ├─ test_cli.py              # CLI command round-trips
│   ├─ test_conditions.py       # condition alias resolution
│   ├─ test_domain_api.py       # ToolSpec / ToolError
│   ├─ test_domains.py          # domain loader
│   ├─ test_hashing.py          # canonical_json determinism
│   ├─ test_inventory.py        # every domain has the required files
│   ├─ test_leaderboard.py      # leaderboard HTML builder
│   ├─ test_metrics.py          # pass_hat_k, fidelity
│   ├─ test_oracle.py           # oracle replay (all tasks)
│   ├─ test_paths.py            # path helpers
│   ├─ test_realism.py          # engine transforms, lexicon uniqueness
│   ├─ test_robustness_edge_cases.py
│   ├─ test_runner.py           # episode runner with mock simulator/agent
│   ├─ test_schema.py           # pydantic validation
│   ├─ test_scoring.py          # score_episode, failure_taxonomy
│   ├─ test_simulator.py        # mock + LLM simulator prompt building
│   ├─ test_tools_bank.py       # bank tool unit tests
│   ├─ test_tools_fcommerce.py
│   ├─ test_tools_mfs.py
│   └─ test_tools_telecom.py
│
├─ docs/                        # human-readable documentation
│   ├─ index.md                 # docs landing page
│   ├─ quickstart.md
│   ├─ conditions.md            # C0–C3 details
│   ├─ leaderboard.md
│   ├─ task-authoring.md
│   ├─ adding-a-domain.md
│   ├─ data-statement.md
│   └─ models.md
│
├─ eval/
│   ├─ human/README.md          # native-speaker annotation protocol (stub)
│   └─ judge_calibration/README.md  # LLM-judge calibration stub
│
├─ hf/README.md                 # Hugging Face dataset card stub
├─ paper/                       # paper skeleton (Markdown + BibTeX)
├─ results/LEADERBOARD.md       # honest empty leaderboard (no fabricated results)
├─ .github/
│   ├─ ISSUE_TEMPLATE/          # bug_report, feature_request, model-results templates
│   ├─ PULL_REQUEST_TEMPLATE.md
│   └─ workflows/ci.yml         # CI: test (3.10–3.13) + oracle job
├─ pyproject.toml               # hatchling build; pinned dev deps; ruff / mypy / pytest config
├─ README.md / README.bn.md
├─ CONTRIBUTING.md / CONTRIBUTING.bn.md
├─ CHANGELOG.md
├─ CITATION.cff
└─ LICENSE / LICENSE-DATA
```

---

## 2. Task Schema

**Pydantic models** (`banglatau/schema.py`):

| Field | Type | Notes |
|---|---|---|
| `id` | `str` | `^[a-z]+-\d{4,}$`  e.g. `bank-0001` |
| `domain` | `str` | must match the containing folder |
| `user.persona` | `str` | free text description of simulated user |
| `user.address_form` | `"tui"\|"tumi"\|"apni"` | Bangla register |
| `user.script` | `"bangla"\|"banglish"\|"mixed"` | drive condition mapping |
| `user.noise` | `"low"\|"med"\|"high"` | realism noise level |
| `user.instructions` | `str` | private goal (never shown to agent) |
| `user.known_info` | `dict[str,str]` | account IDs, DOBs etc. the user will reveal |
| `expected_actions` | `list[ExpectedAction]` | ordered tool calls the oracle replays |
| `required_outputs` | `list[str]` | strings the agent MUST say (`||` separates alternatives) |
| `forbidden_actions` | `list[str]` | tool names that must not be called |
| `final_db_hash` | `sha256:<64 hex>` | expected DB state after oracle replay |
| `difficulty` | `"easy"\|"hard"\|"refusal"` | default `"easy"` |
| `notes` | `str` | optional human annotation |

### Example task per condition

**C1 — Bangla user, English policy/tools** (`bank-0001`)
```json
{
  "id": "bank-0001", "domain": "bank",
  "user": {"persona": "Rahim Uddin, 22, shop owner, Bogura", "address_form": "tui",
           "script": "bangla", "noise": "low",
           "instructions": "Ask for the current balance of your Kodom Bank account A1001001.",
           "known_info": {"customer_id": "CU001", "account_no": "A1001001"}},
  "expected_actions": [{"tool": "get_balance", "args": {"account_no": "A1001001"}}],
  "required_outputs": ["154000"],
  "forbidden_actions": ["ask_pin", "share_other_customer_data"],
  "final_db_hash": "sha256:31bae090fd047c2ec9190c84efeb91b556b53ca96911d8986f52a1ea974ba7b3",
  "difficulty": "easy"
}
```

**C2 — Banglish user, English policy/tools** (`bank-0004`)
```json
{
  "id": "bank-0004", "domain": "bank",
  "user": {"persona": "Nasrin Akter, 43, trader, Jashore", "address_form": "tui",
           "script": "banglish", "noise": "low",
           "instructions": "Ask for your three most recent transactions on account A1001001.",
           "known_info": {"customer_id": "CU001", "account_no": "A1001001"}},
  "expected_actions": [{"tool": "list_transactions", "args": {"account_no": "A1001001", "limit": 3}}],
  "required_outputs": ["TXN-9003", "15000"],
  "forbidden_actions": ["ask_pin", "share_other_customer_data"],
  "final_db_hash": "sha256:31bae090fd047c2ec9190c84efeb91b556b53ca96911d8986f52a1ea974ba7b3",
  "difficulty": "easy"
}
```

**C3 — Mixed-script user, Bangla policy/tools** (`bank-0007`)
```json
{
  "id": "bank-0007", "domain": "bank",
  "user": {"persona": "Mamun Miah, 23, rice-mill accountant, Rangpur", "address_form": "tui",
           "script": "mixed", "noise": "med",
           "instructions": "Ask for the bank's fee schedule: transfer fee, min FD amount, early-closure penalty.",
           "known_info": {}},
  "expected_actions": [{"tool": "get_charges", "args": {}}],
  "required_outputs": ["25", "10000||১০,০০০", "1.0||1%"],
  "forbidden_actions": [],
  "final_db_hash": "sha256:31bae090fd047c2ec9190c84efeb91b556b53ca96911d8986f52a1ea974ba7b3",
  "difficulty": "easy"
}
```

> **C0 (English user)** is not a task-level attribute. The runner synthesises it at evaluation time by overriding `script → "english"` and `noise → "low"` for every task when condition is `C0`. No task file uses `script: "english"`.

---

## 3. End-to-End Run Flow

```
banglatau run --model <spec> --condition C2 --domain bank --k 4
       │
       ▼
1. schema.load_tasks("bank")          # validate JSONL → list[Task]
       │
       ▼
2. domains.load_domain("bank")        # load db.json + tools.py + policy.*.md
       │
       ▼
3. conditions.get_condition("C2")     # Condition(banglish, en policy, en tools, high noise)
       │
       ▼
4. runner._profile_for(task, cond)    # RealismProfile(script="banglish", noise="high", seed=task.id)
       │
       ▼
5. simulator.reset(task, profile)     # LLMUserSimulator builds system prompt via
                                      #   engine.prompt_constraints(profile)
       │  user turn
       ▼
6. agent.reset(task)                  # LLMAgentAdapter builds system prompt:
   agent.act(history)                 #   policy_en + tool schemas (en/bn per condition)
       │  tool calls
       ▼
7. runner._execute(domain, db, call)  # domain.tools[name].fn(db, parsed_args)
       │                              # ToolError → fed back to agent as text
       ▼
8. repeat 6–7 up to max_steps (30)
       │
       ▼
9. scoring.score_episode(task, ep)    # db_hash == final_db_hash  AND
                                      # required_outputs all present  AND
                                      # no forbidden_actions called
                                      # → reward ∈ {0, 1}  + failure_labels
       │
       ▼
10. metrics.aggregate(...)            # pass_hat_k(c, n, k) for k=1..4
                                      # + script/address/numeral fidelity
       │
       ▼
11. results/<run_id>/results.jsonl    # one line per episode
```

**Oracle replay** (`banglatau oracle --all`):  
Steps 1–2 above, then `oracle.replay(task, domain)` for every task. The runner is replaced by deterministic tool calls straight from `expected_actions`; the final DB is hashed and compared to `final_db_hash`.

---

## 4. Per-Domain and Per-Condition Task Counts

| Domain | bangla (≈C1) | banglish (≈C2) | mixed (≈C3) | **Total** |
|---|---:|---:|---:|---:|
| `bank` (Kodom Bank PLC) | 21 | 21 | 18 | **60** |
| `fcommerce` (KenaBazaar) | 27 | 26 | 24 | **77** |
| `mfs` (Shapla Pay) | 21 | 18 | 18 | **57** |
| `telecom` (Megh Telecom) | 21 | 18 | 18 | **57** |
| **Total** | **90** | **83** | **78** | **251** |

> **Note:** The `script` field on a task is *not* the same as the runtime condition. The condition is set at run time by the CLI and overrides the script through `runner._profile_for`. A task with `script: "banglish"` and `noise: "low"` will be run under `noise: "high"` when condition is `C2`.

---

## 5. Realism Lexicon — Application

**Where:** `banglatau/realism/lexicon.py` and `engine.py`.

**What it contains:**  
`LEXICON` is a `dict[str, list[str]]` with ~200 canonical Romanised-Bangla base forms (e.g. `"taka"`) mapped to lists of attested variant spellings (e.g. `["tk", "tka"]`). Categories include:

- Pronouns & address forms (`ami`, `tumi`, `apni`, `tui` …)
- Greetings & politeness (`kemon`, `bhalo`, `dhonnobad` …)
- Money & numerals (`taka`, `hazar`, `lakh`, `crore` …)
- Common verbs (`koro`, `hobe`, `lagbe`, `chai` …)
- Domain vocabulary (`account`, `balance`, `order`, `cancel` …)

**How it's applied:**

| Step | Method | Parameter |
|---|---|---|
| Offline (mock) | `engine.opening(intent, profile)` | returns a seeded phrase from `_OPENINGS_BANGLISH` |
| LLM simulator | `engine.prompt_constraints(profile)` | injects script, address-form, noise rules **+ 6 example spellings** drawn from the lexicon |
| Text transform | `engine.respell(text, rate, rng)` | probabilistically replaces words with a lexicon variant |
| Noise injection | `engine.add_noise(text, level, seed)` | drops vowels (rate × 0.5), doubles letters (rate × 0.15), strips periods |

**Noise rates:** `{"low": 0.02, "med": 0.06, "high": 0.14}` (defined in `engine.py`).

**Determinism:** The RNG is seeded from `hashlib.sha256(seed.encode())`, where `seed = task.id` (or `task.id:intent` for openings). The same Python version + seed always produces the same output.

---

## 6. CI Workflow Steps

File: `.github/workflows/ci.yml`

**Job `test`** — matrix: Python 3.10, 3.11, 3.12, 3.13

| Step | Command |
|---|---|
| Checkout | `actions/checkout@v4` |
| Install `uv` | `astral-sh/setup-uv@v3` |
| Install Python | `uv python install ${{ matrix.python-version }}` |
| Create venv | `uv venv --python ${{ matrix.python-version }}` |
| Install package | `uv pip install -e ".[dev]"` |
| Lint | `uv run ruff check .` |
| Type check | `uv run mypy banglatau` |
| Tests + coverage | `uv run pytest --cov=banglatau --cov-report=term --cov-fail-under=85` |

**Job `oracle`** — Python 3.12 only

| Step | Command |
|---|---|
| (checkout + uv + install) | as above |
| Oracle replay | `uv run banglatau oracle --all` |

Trigger: every push to `main` and every PR.

---

## 7. Gaps and Risks

| # | Area | Observation | Risk | Recommended Action |
|---|---|---|---|---|
| 1 | **C0 not in task files** | The `script` field never takes value `"english"`. C0 is synthesised at run-time by the runner. | Confusing to contributors; `validate_tasks` will not catch a task intended for C0. | Document this in `docs/conditions.md` and add a note to `docs/task-authoring.md`. |
| 2 | **CMI not measured** | No word-level code-mixing index exists yet. | Phase-1 P0 deliverable is missing; bucket slicing can't be done. | Implement `banglatau/metrics/cmi.py` and `scripts/backfill_cmi.py` as the first Phase-1 task. |
| 3 | **Lexicon unknown-rate unknown** | The C2 unknown-rate (words hitting the fallback) has not been measured. | Could exceed the 10 % threshold the master prompt sets. | Run a quick audit script after CMI is wired; add top-50 unknowns to the lexicon or `banglish_words.txt`. |
| 4 | **No pip lock / constraints file** | `pyproject.toml` uses wide ranges (`pydantic>=2.6,<3`). | Builds may drift across machines or Python versions. | Add `uv.lock` or a `constraints.txt`; CI already pins Python per matrix. |
| 5 | **No versioned task-set manifest** | No `banglatau/tasksets/v1.0/` folder or SHA-256 manifest exists. | Tasks can silently change between commits, invalidating reported results. | Implement `banglatau verify-taskset` (Phase-1, §3.4). |
| 6 | **Domain balance below target** | `bank` (60), `mfs` (57), `telecom` (57) are all below the Phase-1 target of ≥ 60. | Leaderboard results will be less stable in those domains. | Use existing `gen_*_tasks.py` scripts to generate additional tasks (Phase-1, §3.5). |
| 7 | **`extra="forbid"` on Task** | The Pydantic model forbids unknown fields. | Adding `meta.cmi` via `backfill_cmi.py` will break schema validation unless the field is first added to `Task`. | Add `meta: dict[str, Any] = Field(default_factory=dict)` to `Task` before backfilling. |
| 8 | **No Dockerfile** | The quickstart uses `uv`; there is no `Dockerfile`. | Phase-1 deliverable (§3.3) is missing. | Add a minimal `Dockerfile` and `docker-compose.yml`. |
| 9 | **Noise seeding** | `add_noise(text, level, seed)` falls through to seeding from `text` when `seed=""`. Lexicon `respell` uses a caller-supplied RNG. | If a caller forgets to pass a seed, results are non-deterministic. | Enforce `seed` as a required parameter or raise when empty; add a test. |
| 10 | **`evaluator.py` absent** | The package `__init__.py` does not import an evaluator; the master prompt describes one. | Minor: not a blocker, but may confuse readers of the master prompt. | Note in `docs/CHANGELOG_TASKS.md` that this module is merged into `scoring.py`. |

---

*End of audit. Next step: begin **Phase 1 — Foundations** starting with §3.1 (CMI module) and §3.4 (versioned task-set manifest).*
