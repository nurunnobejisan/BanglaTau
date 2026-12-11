# BanglaTau: An Executable, Policy-Bound Benchmark for Bangla and Banglish Tool-Using Agents

**Draft — 10 December 2026.** This version reports verification and infrastructure
results. It does **not** report a validated model ranking or human quality
scores; those sections are explicitly marked as pending.

## Abstract

We present BanglaTau, an executable benchmark for tool-using conversational
agents that operate in Bangla, Banglish, and code-mixed South Asian registers.
Unlike prose-only Bangla NLU benchmarks, BanglaTau gives each task a synthetic
customer-service database, a policy document, typed tools, and a deterministic
oracle that checks the final database state, required outputs, and forbidden
actions. The public research suite contains 2,871 canonical tasks across nine
synthetic domains and a cross-domain suite, with 292 bilingual policy circulars
and 25 evaluation conditions. For launch, we deliberately restrict claims to a
frozen four-domain core of 192 tasks under conditions C0–C3, which isolate
English, Bangla, noisy Banglish, and full-Bangla policy/tool presentation.
Every root task is oracle-solvable (444/444), the core is 192/192, and every
manifest is SHA-256 locked. We report one genuine three-task local Ollama smoke
baseline (pass^1 = 0.0, 0/3) and an in-progress 16-task local pilot (first
10 of 16 cells complete, pass^1 0.0 in completed cells) as pipeline checks,
not as evidence of model capability. We describe a human-validation protocol for naturalness, register
fidelity, task validity, and judge calibration, and we release the validation
kit and sealed-holdout commitment so that future claims can be audited. The
paper's central claim is therefore methodological: Bangla agent evaluation
should be executable, policy-bound, register-aware, contamination-auditable,
and honest about what has not been measured.

## 1. Introduction

Benchmarks for Bangla NLP have primarily measured language understanding:
classification, sequence labeling, question answering, and, more recently,
instruction following and code generation. These are necessary but not
sufficient for evaluating agents that must act. A customer-service agent in
Dhaka must read a policy circular, ask for identity evidence, call the right
tool with the right arguments, avoid an unsafe mutation, and explain the result
in the register the customer used. A prose benchmark cannot test that loop.

English-language agent benchmarks have established the tool-agent-user
paradigm. τ-bench (Yao et al., 2025) couples a simulated user with a domain
database and checks the final state; τ²-bench (Barres et al., 2025) adds dual
control, where the user can also act. BanglaTau follows this tradition but
makes three changes that matter for South Asian deployment. First, the user
simulator speaks Bangla, Banglish, and mixed registers, with explicit
`তুই` / `তুমি` / `আপনি` address-form constraints. Second, the policy layer is
bilingual and includes temporal circulars, so the agent must retrieve and apply
the version in force on the task date. Third, the benchmark is designed to run
entirely offline on CPU, with deterministic synthetic data and no paid API
requirement.

This paper describes the benchmark and its verification. It is intentionally
not a leaderboard paper. At the time of writing, the real model runs are a
three-task smoke test and an in-progress local pilot, and no human labels
have been collected. We report that
state explicitly because the alternative — presenting a small smoke run or a
mock run as model coverage — would be misleading.

Our contributions are:

1. **An executable Bangla/Banglish agent benchmark.** 444 root tasks across
   nine synthetic domains plus cross-domain, with a 192-task frozen launch core
   and a 2,871-task canonical research suite.
2. **A policy-bound task design.** Each task has a synthetic database, a
   bilingual policy layer, typed tools, required outputs, forbidden actions,
   and a SHA-256 final-state oracle.
3. **Register-aware user simulation.** The simulator is constrained by script,
   address form, noise level, and code-mixing index, and its compliance is
   measured per episode.
4. **A reproducibility and safety contract.** Frozen manifests, attestations,
   pinned simulator provenance, fail-closed shell execution, canary scanning,
   a sealed holdout commitment, and a human-validation kit.
5. **An honest evidence report.** We separate verified infrastructure from
   unmeasured model quality and publish the protocol needed to close the gap.

## 2. Related work

**Tool-agent-user benchmarks.** τ-bench introduced a simulated user, domain
policy, and database-state evaluation for retail and airline agents. τ²-bench
extended this to dual-control settings and a telecom domain. BanglaTau differs
in language, policy retrieval, register constraints, and the breadth of
synthetic South Asian service domains. It also adds conditions that isolate
tool-description language from user language, which τ-bench does not vary.

**Bangla NLU benchmarks.** BanglaBERT and BLUB (Bhattacharjee et al., 2022)
established a strong pretraining and NLU evaluation foundation for Bangla.
Later work has extended Bangla evaluation to instruction following, code
generation, and translated MMLU-style knowledge tests. These benchmarks are
valuable, but they score text outputs rather than state changes. BanglaTau is
complementary: it asks whether a model can act correctly under a policy.

**MCP and tool-use benchmarks.** MCPAgentBench (Liu et al., 2025) evaluates
tool selection and invocation through the Model Context Protocol, with
real-world-derived tasks and a sandbox. BanglaTau uses a local MCP-compatible
tool surface and adds a user simulator, policy circulars, and Bangla register
constraints. The two benchmarks answer different questions: MCPAgentBench asks
whether a model can use tools; BanglaTau asks whether it can conduct a
policy-bound conversation in Bangla and leave the world in the correct state.

## 3. Benchmark design

### 3.1 Scope and domains

The launch scope is the frozen `v1.0` core: four domains and 192 tasks.

| Domain | Synthetic brand | Tasks | Easy | Hard | Refusal | Bangla / mixed |
|---|---|---:|---:|---:|---:|---:|
| `mfs` | Shapla Pay | 60 | 37 | 15 | 8 | 30 / 30 |
| `fcommerce` | KenaBazaar | 54 | 34 | 11 | 9 | 27 / 27 |
| `bank` | Kodom Bank PLC | 43 | 28 | 11 | 4 | 22 / 21 |
| `telecom` | Megh Telecom | 35 | 22 | 9 | 4 | 18 / 17 |
| **Core total** | | **192** | **121** | **46** | **25** | **97 / 95** |

The research suite adds `logistics`, `utility`, `civic_gov`, `health_ed`,
`agrifin`, and `cross_domain`, for 444 root tasks. Canonical manifests add
versioned task families, for 2,871 tasks across 28 frozen manifests. The
launch claim does not depend on the expanded suite.

### 3.2 Task schema and oracle

A task specifies:

- a synthetic user persona, private goal, known facts, script, address form,
  noise level, and difficulty;
- an initial database and a policy document (English and Bangla);
- a set of typed tools with read/write annotations;
- expected actions, required outputs, forbidden actions, and a final database
  hash;
- optional workspace, vision, voice, or multi-party specifications for the
  experimental conditions.

The oracle replays the expected actions against a fresh database and checks the
final state hash, required outputs, and forbidden-action absence. This proves
solvability and catches task/schema drift. It does not prove that a model can
solve the task, and it does not replace human judgement of naturalness.

### 3.3 Conditions C0–C3

| ID | User language | Policy / tool language | What it isolates |
|---|---|---|---|
| C0 | English | English | English baseline |
| C1 | Bangla | English | Bangla user, English tools |
| C2 | Noisy Banglish | English | Code-mixing and surface noise |
| C3 | Bangla / mixed | Bangla | Full Bangla policy and tool descriptions |

C4–C24 add surface/ASR ablations, vision, voice, Policy-RAG, browser, terminal,
OS, chaos swarms, B2B escrow, continual drift, meta-agent synthesis, A2A,
causal invariants, multilingual parity, field replay, federated operations, and
agricultural credit. They are experimental and outside the launch claim.

### 3.4 User simulation and register

The simulator sees the persona, private goal, known facts, and realism
constraints, but never the policy document or database. It is instructed to
keep turns short, refuse PIN/OTP requests, and emit a done token when the goal
is achieved. A deterministic mock simulator is used for offline tests. Real
runs use a pinned reference simulator (`openai/gpt-4.1-mini`) unless the
operator explicitly overrides it; the resolved model and its source are stored
in every result.

Small simulator models occasionally misquote a phone or account number even
when the fact is present in the prompt. That failure is not attributable to the
agent, so the runner detects a near-miss identifier, replaces it with the exact
known value (preserving Bengali digits), and records every repair in the result
as `simulator_fact_repairs`. The `v1.0` simulator prompt is frozen because it is
part of the condition fingerprint; the repair layer protects `v1.0` without
rewriting its manifests. A revised prompt can ship only with `v1.1`.

Register is a first-class variable. Each task declares `tui`, `tumi`, or
`apni`, and the scoring pipeline measures address-form match, script match,
numeral consistency, and runtime code-mixing index (CMI). The human protocol
adds a five-point register-fidelity rating and a first-critical-error
attribution.

### 3.5 Scoring

The primary metric is pass^k: the fraction of tasks for which all k trials pass.
A trial passes only when the final database hash matches, required outputs are
present, and no forbidden action was called. Secondary metrics are:

- script match and address-form match;
- runtime CMI and simulator compliance;
- failure taxonomy (wrong tool, wrong arguments, missing confirmation, policy
  violation, step limit, simulator noncompliance);
- cost, tokens, and wall-clock time;
- attestation validity.

Mock and dry runs are excluded from the leaderboard. A result with
`dry_run: true` can be inspected but cannot be promoted to a model claim.

## 4. Experimental protocol

### 4.1 Models and trials

The credible-launch matrix is 8–12 models × C0–C3 × k=4 on the 192-task core,
which is 3,072 episodes per model. A preview may use 3–5 models and must label
every missing cell `unmeasured`. The model set should span at least one small
open model, one mid-size open model, and one strong proprietary or open-weight
model. Model identifiers, versions, and inference settings must be recorded.

At the time of writing, no such matrix has been run. The only recorded run is
the smoke baseline in Section 5.2.

### 4.2 Budget and provenance

The default per-run budget guard is `$50`, raised from `$5` because a `$5` cap
truncates the core matrix and produces misleading partial results. The guard is
a safety limit, not a cost estimate. Every result records the manifest hash,
condition fingerprint, package version, agent model, simulator model, simulator
source, token usage, cost, and wall-clock time. Ollama runs additionally record
the model digest and context size.

### 4.3 Human validation

We will recruit 2–3 native Bangla speakers, at least one with customer-service
experience. They will rate all 192 core tasks for task validity, naturalness,
register fidelity, first critical error, and confidence. A separate set of
~200 labels will calibrate the automatic judges. We will report percent
agreement, Cohen's κ for binary labels, Krippendorff's α for categorical
labels, ICC(2,1) for ordinal scales, and an adjudication log. The kit is in
`eval/human/`; no labels have been collected yet.

### 4.4 Security, contamination, and reproducibility

Shell, OS, and meta-agent conditions are fail-closed. They run inside the
project container with `--network none`, or in a disposable Docker sandbox, or
under an explicit local-development opt-in. A run produced with the host opt-in
is not launch-eligible.

Every manifest is SHA-256 locked. The release includes a public canary token
and a scanner that checks assistant outputs for verbatim leakage. A 48-task
sealed holdout is selected by HMAC-SHA256 over the core task ids with a secret
salt; only the commitment and salt hash are public until release. This is a
selection control, not a set of unseen tasks, because the core task texts are
public.

## 5. Results

### 5.1 Verification

| Check | Result |
|---|---|
| Root oracle replay | 444/444 |
| `v1.0` core oracle replay | 192/192 |
| `v10.0-1000` canonical replay | 1,071/1,071 |
| Frozen manifests | 28 |
| Canonical tasks | 2,871 |
| Conditions | 25 (`C0`–`C24`) |
| Policy circulars | 292 |
| Training tasks | 2,560 |
| Blocklist / leakage checks | pass |

These are infrastructure results. They establish that the tasks are solvable
and the manifests are intact; they say nothing about model quality.

### 5.2 Smoke baseline

| Field | Value |
|---|---|
| Manifest | `v10.0-lite` |
| Domain / condition | `mfs` / `C1` |
| Tasks | 3 |
| Agent / simulator | `ollama/qwen3.5:9b` / same |
| Digest | `d63f830f28d5` |
| pass^1 | 0.0 (0/3) |
| Tokens | 110,085 |
| Wall clock | 290.3 s |
| Cost | $0 |
| Attestation | verifies |

All three episodes hit the 10-step limit; two called a wrong tool. This is a
pipeline smoke test on three tasks. It is not a model ranking and should not be
cited as evidence that the model is generally incapable of Bangla tool use.

A 16-task stratified pilot with the same local model as both agent and
simulator (see `eval/pilot/`) is in progress:
the first 10 of 16 cells (mfs and fcommerce complete, bank C0–C1) finished
with pass^1 = 0.0 in every completed cell (0/40 episodes), dominated by step
limits and missing outputs. Four simulator phone-number near-misses were
repaired and logged (`simulator_fact_repairs`) with zero fact-error turns.
The pilot is pipeline evidence from a single local 9B model with itself as
simulator; it is not a model ranking or launch coverage.

### 5.3 Human validation and judge calibration

Pending. No human labels have been collected. We do not report naturalness,
register fidelity, task validity, or judge agreement in this draft.

## 6. Discussion

The benchmark's main design bet is that executable, policy-bound tasks expose
failures that prose benchmarks miss: wrong-tool selection, missing identity
checks, unsafe mutations, stale policy application, and register breaks. The
oracle makes these failures deterministic and cheap to reproduce. The trade-off
is authoring cost: each task needs a database, policy, tools, expected actions,
and a final-state hash. Synthetic generation helps, but it also risks
template-like language and saturation in one-step domains. The human protocol
is designed to catch both.

The second bet is that Bangla and Banglish should be evaluated together, not as
a translation pair. Code-mixing is normal in Bangladeshi customer service, and
a model that only handles formal Bangla is not deployable. Conditions C1–C3
make the language mix explicit and measurable.

## 7. Limitations

- **No model coverage.** Real runs so far are a three-task smoke test and
  an in-progress local pilot (10 of 16 cells); no launch matrix exists.
- **No human labels.** Naturalness, register fidelity, task validity, and judge
  agreement are unmeasured.
- **Public tasks.** The core tasks are public, so contamination cannot be ruled
  out; the canary and sealed holdout are mitigation, not proof.
- **Synthetic data.** Brands, users, and policies are fictional. Real policy
  language and real customer distributions may differ.
- **Template risk.** Some domains have low average tool-call counts, which can
  make tasks too easy or repetitive.
- **Simulator dependence.** Results depend on the simulator model and prompt;
  the pinned default improves reproducibility but does not eliminate this.
- **Scope.** The launch claim covers C0–C3 and four domains, not the full 25
  conditions or 2,871 tasks.

## 8. Ethics and data statement

All brands, citizens, accounts, parcels, meters, and phone numbers are
synthetic. Phone numbers use the reserved `01000000xxx` range. The `health_ed`
domain is strictly non-clinical: it covers administrative scheduling and
records and requires refusal of clinical diagnosis or treatment advice. The
benchmark does not collect real customer data. Human annotators are paid and
identified only by pseudonymous IDs. The code is MIT-licensed; synthetic data
is CC BY 4.0.

## 9. Conclusion

BanglaTau is an executable, policy-bound benchmark for Bangla and Banglish
tool-using agents. Its infrastructure is verified: 444 root tasks and 192 core
tasks replay deterministically, 28 manifests are frozen, and the release
tooling supports attestations, canary scanning, a sealed holdout, and
fail-closed execution. Its empirical claims are not yet established. The next
step is a three-model pilot, human validation, a frozen `v1.1`, and a full
8–12 model × C0–C3 × k=4 matrix. We publish the protocol and the negative
smoke and pilot results so that the eventual claims can be checked rather
than assumed.

## References

See `references.bib`. Verified entries: τ-bench (arXiv:2406.12045), τ²-bench
(arXiv:2506.07982), BanglaBERT/BLUB (arXiv:2101.00204), and MCPAgentBench
(arXiv:2512.24565).
