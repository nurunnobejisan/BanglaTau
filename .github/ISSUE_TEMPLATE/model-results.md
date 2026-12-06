---
name: Model results
about: Submit a validated benchmark run for the leaderboard
title: "results: "
labels: results
assignees: ''
---

**Model ids (LiteLLM)**
- Agent:
- User simulator:

**Run configuration**
- Domains:
- Conditions (C0–C3):
- Trials per task:
- Seed / budget:

**Files**
<!-- Link to results/*.json in your fork or paste the summary JSON. -->

**Verification**
- [ ] `uv run banglatau oracle --all` passed locally
- [ ] `uv run banglatau verify-taskset v1.0` passed locally
- [ ] Results contain task fingerprints and final DB hashes
- [ ] No API keys or secrets included
