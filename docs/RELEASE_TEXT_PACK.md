# BanglaTau Launch & Release Text Pack (v2.1.1 → v5.0)

Canonical release phrasing for README, social posts, the paper and the Hugging
Face card. Keep this file in sync with the version history below.

---

## One-liner (Repository / Hugging Face)

> **BanglaTau**: An open-source, executable benchmark for evaluating Bangla and
> Banglish tool-calling agents across cross-domain workflows, regional dialects,
> dual-control user guidance, policy retrieval, noisy voice interactions, and
> multi-session memory — verified by deterministic database state hashes.

---

## Tagline (Bangla / বাংলা)

> **BanglaTau — বাংলা ও বাংলিশ কাস্টমার-সার্ভিস AI এজেন্ট যাচাইয়ের প্রথম
> এবং প্রথম এপেন-সোর্স এক্সিকিউটেবল বেঞ্চমার্ক, যেখানে ফাইনাল
> ডেটাবেজ স্টেট হ্যাশ, আঞ্চলিক ডায়ালেক্ট, ডুয়াল-কন্ট্রোল ইউজার
> গাইডেন্স, পলিসি RAG এবং ভয়েস ইন্টারেকশনের মাধ্যমে এজেন্টের
> বাস্তব সক্ষমতা মাপা হয়।**

---

## Release Progression Summary

| Tag | Release name | Conditions / scope |
| --- | --- | --- |
| **v2.1.1** | Bug Hardening & Quarantined Cell Recovery | DB state isolation, NFC Unicode hashing, Ollama JSON repair, quarantine carry-over. 336-task hardening baseline. |
| **v3.0.0** | BanglaTau-Flagship Core | 416 tasks (4 domains + Cross-Domain chaining), C6 dialects, C7 ASR noise, C8 prompt injection, `banglish-normalizer` ablation, MCP v2, Vercel v3 leaderboard. |
| **v3.5.0** | BanglaTau-Dual | 516 tasks + `gov` utility domain, Dec-POMDP dual-control user tools, decoupled error attribution, PR auto-verifier. |
| **v4.0.0** | BanglaTau-Omni | 636 tasks + C9 policy RAG (500+ docs), C10 noisy Bangla voice-note modality, Bangla-Entity intake. |
| **v5.0.0** | BanglaTau-Live | 716+ tasks + C11 multi-session SLA memory, `--perturb-seed` anti-contamination, `init-domain` SDK, automated LaTeX paper compiler, HF Spaces live arena. |

### v3.0 — Flagship Core (416 tasks)

- **416 oracle-verified tasks** across the four core services plus a new
  `cross_domain` chaining suite (+80 cross-domain workflows chaining ≥ 2 of
  Shapla Pay / KenaBazaar / Kodom Bank / Megh Telecom per episode).
- **Conditions C6–C8**: regional dialect injection (Sylheti, Chittagonian,
  Noakhali, Barishali), ASR phonetic noise with digit-by-digit phone/NID handling,
  and indirect prompt injection inside user-editable delivery fields.
- **`banglish-normalizer`** behind `--normalize-banglish` with regex-span masking
  (IDs, phone numbers, currency figures and tool JSON args never mutated).
- **Judges v2**: token-level Code-Mixing Index (CMI), `tui`/`tumi`/`apni`
  register consistency, hard C8 security gate (`reward = 0` on unauthorized
  writes / system-prompt leaks).
- **MCP v2**: `banglatau mcp-serve` over stdio + streamable-http, domain tools.
- **Trajectory signing**: deterministic `SHA-256` over
  `(benchmark_version, task_ids, tool_calls, final_db_hashes)`.

### v3.5 (BanglaTau-Dual) — 516 tasks

- Dec-POMDP dual-control simulator (`banglatau/user_sim/affordance_user.py`).
- 5th utility domain `gov` (prepaid electricity/gas, NID smart-card correction,
  utility bill reconciliation) + 100 tasks (40 single-control, 60 cross-domain
  dual-control).
- Decoupled error attribution into `backend_tool_error` /
  `user_guidance_communication_error` / `coordination_deadlock`.

### v4.0 (BanglaTau-Omni) — 636 tasks

- **C9**: 500+ document structured policy corpus + `search_policies(query,
  effective_date)`; 60 oracle-verified policy RAG tasks.
- **C10**: audio modality adapter (WAV/FLAC + `faster-whisper` / MMS hooks),
  noisy Bangla voice-note fixtures, `Bangla-Entity` intake suite (address
  parsing, 10/13/17-digit NID, code-switched digits).

### v5.0 (BanglaTau-Live) — 716+ tasks

- **C11**: multi-session memory + deterministic `advance_clock(hours)` SLA
  time-jumps; 80 oracle-verified multi-session tasks.
- **`--perturb-seed`**: deterministic anti-contamination perturbation keeping
  oracle assertions isomorphic.
- **`init-domain` SDK**: scaffold ready-to-run custom domains.
- **Automated research paper compiler**: `scripts/build_paper.py` from
  `web/public/data/banglatau-data.json` (C0–C11 heatmap, normalizer ablation,
  dual-control attribution, Pareto frontier).
- **HF Spaces live arena**: `spaces/app.py`.

---

## Launch Copy — English

> BanglaTau is the first open-source executable benchmark for Bangla- and
> Banglish-speaking customer-service AI agents. It measures a real agent’s
> ability to follow policy, call deterministic tools, and leave the database in
> the state the user is owed — across payments, shopping, banking, telecom and
> utilities, with regional dialects, noisy ASR, dual-control guidance, policy
> retrieval, voice notes and multi-session memory.
>
> Every task is oracle-verified by deterministic database state hashes
> (`sha256:<hex>` over canonical JSON).
>
> Releases: v2.1.1 (hardening) → v3.0.0 (flagship core, 416 tasks) → v3.5.0
> (BanglaTau-Dual, 516 tasks) → v4.0.0 (BanglaTau-Omni, 636 tasks) → v5.0.0
> (BanglaTau-Live, 716+ tasks).

## Launch Copy — বাংলা

> BanglaTau হলো বাংলা ও বাংলিশ কাস্টমার সার্ভিস এজেন্টদের যাচাই করার
> প্রথম এবং প্রথম এপেন-সোর্স এক্সিকিউটেবল বেঞ্চমার্ক, যেখানে ফাইনাল
> ডেটাবেজ স্টেট হ্যাশ, আঞ্চলিক ডায়ালেক্স, ডুয়াল-কন্ট্রোল, পলিসি RAG ও
> ভয়েস ইন্টারেকশনের মাধ্যমে এজেন্টের বাস্তব সক্ষমতা মাপা হয়।

---

## Release Gate Commands (consolidated)

```bash
uv run banglatau oracle --all
uv run pytest
uv run mypy .
uv run ruff check .
npm run build        # web/
uv run python scripts/build_paper.py
```
