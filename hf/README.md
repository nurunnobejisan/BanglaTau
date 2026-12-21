---
license: mit
language:
- bn
- en
task_categories:
- text-generation
tags:
- benchmark
- tool-calling
- bangla
- banglish
- banglatau-1000
- agrifin
---

# BanglaTau-AgriFin (`v21.0.0`)

Canonical multilingual agent benchmark (`2,871` experimental canonical tasks across `eval/v10.0-1000`..`eval/v21.0-agrifin`, `100` stratified tasks in `eval/v10.0-lite`, and `192` core `v1.0` tasks) spanning 9 synthetic domains (including `KrishiLoan`) + cross-domain, `292` bilingual circulars, and conditions `C0`–`C24`. Repository: https://github.com/nurunnobejisan/BanglaTau.

**Launch scope:** the frozen 192-task `v1.0` core (`mfs`, `fcommerce`, `bank`, `telecom`) over conditions `C0`–`C3`. Conditions `C4`–`C24` and the 2,871-task canonical suite are experimental. No launch model matrix or human validation has been published yet; see `docs/RELEASE_READINESS.md` in the repository.
