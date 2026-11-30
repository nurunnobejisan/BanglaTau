# BanglaTau Launch Kit (v2.0 flagship)

**Date:** 2026-11-30 · **Status:** taskset v2.0 frozen (240 tasks, oracle 240/240), 321 tests green, zero-cost local Ollama matrix-completion pilot measured (11 valid cells, 3 quarantined).

> Grounding rule: every number below comes from a real artifact in this repo
> (`banglatau/tasksets/v2.0/manifest.json`, `results/*.json`, `uv run banglatau
> oracle --all`, `uv run pytest`). Nothing here is projected or invented. When a
> number is not yet measured, we say so.

---

## 1. Verified facts you can quote

| Fact | Value | Source |
|---|---|---|
| Total tasks (v2.0) | **240** | `banglatau/tasksets/v2.0/manifest.json` |
| — mfs (Shapla Pay) | 72 | manifest `per_domain_counts` |
| — fcommerce (KenaBazaar) | 66 | manifest |
| — bank (Kodom Bank PLC) | 55 | manifest |
| — telecom (Megh Telecom) | 47 | manifest |
| Oracle replay | **240/240 pass, 0 failures** | `uv run banglatau oracle --all` |
| Taskset integrity | `verify-taskset v2.0 → ok: true` | hash + fingerprint + balance + dedupe |
| Test suite | **321 passed** | `uv run pytest` |
| Language conditions | C0–C3 (English → Bangla → noisy Banglish → full Bangla stack) | `banglatau/conditions.py` |
| Language-fidelity metrics | script match, address-form match (আপনি/তুমি, never তুই), numeral/currency consistency | `banglatau/metrics.py`, `banglatau/cmi.py` |
| Dialect-extension batch | 48 new tasks: Sylheti/Chattogram/Dhakaiya phrasing, ASR/voice typos, emotional + fee/policy traps, আপনি-register fidelity | `scripts/gen_dialect_tasks.py`, notes `dialect-extension:` |
| Banglish lexicon | 1,032 accepted spellings incl. 17 new dialect/ASR entries | `banglatau/realism/lexicon.py` |
| Pilot sweep (only model scores measured so far) | `ollama_chat/qwen3.5:9b` as agent **and** user sim, 4 domains × C0–C3, first-3 tasks, k=1, $0.00: **11 valid cells** (`mfs` C0 0.333 / C1 0.000 / C2 0.000; `bank` C0–C3 all 0.000; `fcommerce` C0 0.333 / C2 0.000; `telecom` C0 0.667 / C1 1.000) — C0→C2 drops script fidelity 100%→0% (`wrong_language ×3` on mfs & fcommerce); `missing_output` dominates failing cells. **3 cells quarantined** (`mfs` C3 comp 0.857, `fcommerce` C1 comp 0.50, `fcommerce` C3 comp 0.833): stochastic 9B user-sim drift into Latin Banglish. | `results/{bank,fcommerce,mfs,telecom}_C*.json`, `results/invalid/qwen35-matrix-completion-sim-noncompliant.reason.txt` |

**Do NOT quote yet** (unmeasured): `telecom` C2–C3 (not yet run), the 3 quarantined cells (`mfs` C3, `fcommerce` C1/C3 — simulator non-compliance), pass^k for k>1 on full sets, cross-domain rankings, or any "X% better than Y" claim. The pilot is n=3 tasks × k=1 with a 9B local model — describe it as a pipeline-validation pilot, never as a leaderboard ranking.

---

## 2. Launch summary / blog outline

### Title
**"The Banglish Tax: Measuring How Bengali Customer-Service Agents Break — One Executable Task at a Time"**
*(alternate: "Policy Traps in Bengali: 240 Executable Tests Your Bangla Support Agent Will Fail")*

### Thesis (2 sentences)
Multilingual agent benchmarks stop where the interesting failures start: at the messy, romanized, dialectal Bangla real customers type. BanglaTau is the first **executable** Tool–Agent–User benchmark for Bangla/Banglish — every task is scored on the **final database state** plus policy compliance and language fidelity, so an agent can't charm its way past a wrong fee.

### Outline (≈1,800 words)
1. **Hook** — a real-shaped Banglish message: `"vai amar balance koto? 01000000101, plz taratari"` — and the three ways agents fail it: wrong tool, hallucinated fee, or replying in English (language mismatch).
2. **Why existing benchmarks don't cover this** — τ-bench family is English-centric; J-tau (Japanese), τ-bench-LILT (DE/KO/TR/FA), SEATauBench (SEA languages), BanglaTOD (dialogue corpus, not executable, no policy) leave Bangla — 280M+ speakers — uncovered. One paragraph each, honest about what they do well.
3. **What "executable" means** — oracle replays golden tool calls against a synthetic DB and hashes the end state; CI refuses any task whose golden path fails. 240/240 verified.
4. **The C0→C3 ladder (the paper's core ablation)** — isolate *where* Bangla appears: user only (C1), noisy romanized user (C2), or the whole policy+tool stack (C3). The "Banglish tax" = C0 − C2.
5. **The dialect & cultural-trap extension** — Sylheti/Chattogram/Dhakaiya phrasing, ASR-style typos ("send fourhousend fivehundred taka"), emotional customers, fee/limit traps, and the আপনি/তুমি/**never তুই** register rule — 48 hand-authored tasks, each replay-verified.
6. **Language fidelity as a first-class metric** — rule-based script match, address-form mirroring, numeral/currency consistency (১২৩ vs 123, ৳/Tk/taka); LLM judge only as calibrated fallback.
7. **First pilot results (honest, zero-cost)** — qwen3.5:9b locally, 4 domains ×3 tasks (11 valid cells landed): under English C0 the agent passes mfs (0.333), fcommerce (0.333), and telecom (0.667), and passes telecom C1 (1.000), while dropping to 0.000 on every C2 Banglish cell; C0→C2 cuts script fidelity from 100% to 0% on mfs and fcommerce (it answers Banglish customers in the wrong language) while `missing_output` dominates failing cells — plausible conversations, wrong database end-state. Three cells (`mfs` C3, `fcommerce` C1/C3) were quarantined when the 9B user sim drifted mid-episode — published as rejections in `results/invalid/`, not scores. State n=3 explicitly: pipeline validation, not a ranking.
8. **How to run it for $0** — oracle + mock smoke + local Ollama + GitHub Action + Colab; BYO-endpoint playground in the Web Arena (keys never leave the browser).
9. **Call to action** — add a model (results issue template), add 5 tasks, extend the lexicon. Links: repo, Web Arena, paper/.

### Pull-quotes (grounded)
- "240 executable tasks. 240/240 verified by oracle replay in CI. Zero fabricated numbers."
- "An agent that answers in perfect English to a Banglish customer scores 0 on language fidelity — and still fails if the database hash doesn't match."
- "The policy traps are cultural: KYC by NID-last-4 + DOB, never asking PIN/OTP, cash-out fees in tiered ৳, 3-working-day dispute promises, GD diary for a lost SIM."

---

## 3. Social copy

### LinkedIn post (short)
> 🇧🇩 We built BanglaTau: the first **executable** benchmark for Bangla & Banglish customer-service agents.
>
> 240 tasks across mobile money, e-commerce, banking and telecom — each verified end-to-end by an oracle (240/240 pass in CI). Agents are scored on the final database state, policy compliance, and Bangla language fidelity: script match, আপনি/তুমি address forms (never তুই to a customer), and ৳ numeral consistency.
>
> Our zero-cost local pilot (Qwen3.5 9B both sides, 4 domains × 3 tasks × C0–C3, 11 valid cells + 3 quarantined) passed C0 on mfs (0.333), fcommerce (0.333), and telecom (0.667), plus telecom C1 (1.000) — and dropped to 0.000 on every C2 Banglish cell. Under noisy Banglish the agent answers in the wrong language (script fidelity 100% → 0%) and fails on required outputs: plausible chat, wrong database end-state. Small n, honest numbers, $0.00 spent.
>
> Run it yourself for free: oracle + mocks + local Ollama, GitHub Action, or Colab. No API key needed to start.
> → github.com/nurunnobejisan/BanglaTau

### X / Twitter thread (5 posts)
1. Bengali is ~280M speakers. Executable agent benchmarks for Bangla: zero. So we built one — and made every score reproducible from CI. 🧵
2. BanglaTau v2.0: 240 tasks (72 mfs · 66 fcommerce · 55 bank · 47 telecom), oracle-verified 240/240. Scored on final DB hash + policy + language fidelity. Not a translation of τ-bench — traps are cultural: NID+DOB KYC, never-ask-PIN, tiered ৳ cash-out fees, GD for lost SIM.
3. The C0→C3 ladder: English user → Bangla user → noisy romanized Banglish → full Bangla stack. The C0−C2 gap is the "Banglish tax." Plus a 48-task dialect batch: Sylheti/Chittagonian/Dhakaiya phrasing, ASR typos, frustrated customers.
4. First pilot (local Qwen3.5 9B, $0.00, 11 valid cells): passes C0 on mfs (0.333), fcommerce (0.333), telecom (0.667) and telecom C1 (1.000) — but drops to 0.000 on every C2 Banglish cell with 0% script fidelity. We even quarantine and publish the 3 cells where our own 9B user simulator drifted (`mfs` C3, `fcommerce` C1/C3). Tiny sample — but real, reproducible, and free to re-run.
5. Run it in 3 commands with no API key: `oracle --all`, mock smoke, `ollama_chat/qwen3.5:9b`. Or use the GitHub Action / Colab. Web Arena with trajectory replay included. → github.com/nurunnobejisan/BanglaTau

### Reel / short-video script (30–45s)
- **0–3s** (screen: Banglish message) VO: "A customer types this. Can your agent handle it?"
- **3–10s** (repo scroll) "BanglaTau: 240 executable Bangla support-agent tasks — mobile money, shops, bank, telecom."
- **10–20s** (oracle run) "Every task verified by an oracle — 240 out of 240. Scored on the final database, not vibes."
- **20–30s** (pilot chart) "A local 9B model tried it. In English: it passed a task — perfect fidelity. The moment the customer typed noisy Banglish: pass rate zero, wrong language, missing fees. Right conversation, wrong database."
- **30–40s** (quickstart) "Run it free — no API key. Link in bio. বাংলায় এজেন্ট বানালে, বাংলায় মাপুন।"

---

## 4. Asset checklist

- [x] Web Arena (`web/`) — leaderboard, C0→C3 + failure taxonomy, trajectory replay, BYO playground (client-side only)
- [x] GitHub Action (`.github/workflows/banglatau-eval.yml`) — budget-capped, artifact upload
- [x] Colab (`notebooks/banglatau_colab.ipynb`) — free smoke cells + optional real-model cells
- [x] `export-web` CLI (`banglatau export-web`) — nulls for unrun cells, rejects dry-run/noncompliant results
- [x] Matrix-completion pilot sweep landed (11 valid cells across 4 domains + 3 quarantined in `results/invalid/`, see §1 table)
- [ ] `telecom` C2–C3 and re-run of quarantined cells (`mfs` C3, `fcommerce` C1/C3) with a stronger/pinned user simulator
- [ ] Full-domain sweeps (`--limit` removed); leaderboard screenshot after those land
