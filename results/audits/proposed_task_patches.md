# Proposed task / scorer patches — v5.1 review queue

> **Nothing in this file is applied.** Existing v5.0.0 tasks and scorers are frozen. A human reviewer must approve each item; adopting an item bumps the pinned version (`v5.0.0` → `v5.1.0`) and triggers a full baseline re-run so every table row maps to an immutable `(taskset_version, scorer_version)` pair.

> Generated 2026-12-04T19:21:37+00:00 from the taxonomy in [`failure_taxonomy_v5.md`](failure_taxonomy_v5.md).

## 1. `bank-0002` — `missing_output` (4×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/bank_C0.json` · model `ollama_chat/qwen3.5:9b` · condition `C0` · trial 0
  - `results/ablation-normalized/bank_C1.json` · model `ollama_chat/qwen3.5:9b` · condition `C1` · trial 0
  - `results/ablation-normalized/bank_C2.json` · model `ollama_chat/qwen3.5:9b` · condition `C2` · trial 0
  - `results/ablation-normalized/bank_C3.json` · model `ollama_chat/qwen3.5:9b` · condition `C3` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

## 2. `bank-0003` — `missing_output` (4×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/bank_C0.json` · model `ollama_chat/qwen3.5:9b` · condition `C0` · trial 0
  - `results/ablation-normalized/bank_C1.json` · model `ollama_chat/qwen3.5:9b` · condition `C1` · trial 0
  - `results/ablation-normalized/bank_C2.json` · model `ollama_chat/qwen3.5:9b` · condition `C2` · trial 0
  - `results/ablation-normalized/bank_C3.json` · model `ollama_chat/qwen3.5:9b` · condition `C3` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

## 3. `fcommerce-0001` — `missing_output` (4×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/fcommerce_C0.json` · model `ollama_chat/qwen3.5:9b` · condition `C0` · trial 0
  - `results/ablation-normalized/fcommerce_C1.json` · model `ollama_chat/qwen3.5:9b` · condition `C1` · trial 0
  - `results/ablation-normalized/fcommerce_C2.json` · model `ollama_chat/qwen3.5:9b` · condition `C2` · trial 0
  - `results/ablation-normalized/fcommerce_C3.json` · model `ollama_chat/qwen3.5:9b` · condition `C3` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

## 4. `mfs-0001` — `missing_output` (4×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/mfs_C0.json` · model `ollama_chat/qwen3.5:9b` · condition `C0` · trial 0
  - `results/ablation-normalized/mfs_C1.json` · model `ollama_chat/qwen3.5:9b` · condition `C1` · trial 0
  - `results/ablation-normalized/mfs_C2.json` · model `ollama_chat/qwen3.5:9b` · condition `C2` · trial 0
  - `results/ablation-normalized/mfs_C3.json` · model `ollama_chat/qwen3.5:9b` · condition `C3` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

## 5. `mfs-0002` — `missing_output` (4×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/mfs_C0.json` · model `ollama_chat/qwen3.5:9b` · condition `C0` · trial 0
  - `results/ablation-normalized/mfs_C1.json` · model `ollama_chat/qwen3.5:9b` · condition `C1` · trial 0
  - `results/ablation-normalized/mfs_C2.json` · model `ollama_chat/qwen3.5:9b` · condition `C2` · trial 0
  - `results/ablation-normalized/mfs_C3.json` · model `ollama_chat/qwen3.5:9b` · condition `C3` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

## 6. `bank-0001` — `missing_output` (3×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/bank_C0.json` · model `ollama_chat/qwen3.5:9b` · condition `C0` · trial 0
  - `results/ablation-normalized/bank_C2.json` · model `ollama_chat/qwen3.5:9b` · condition `C2` · trial 0
  - `results/ablation-normalized/bank_C3.json` · model `ollama_chat/qwen3.5:9b` · condition `C3` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

## 7. `mfs-0003` — `missing_output` (3×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/mfs_C1.json` · model `ollama_chat/qwen3.5:9b` · condition `C1` · trial 0
  - `results/ablation-normalized/mfs_C2.json` · model `ollama_chat/qwen3.5:9b` · condition `C2` · trial 0
  - `results/ablation-normalized/mfs_C3.json` · model `ollama_chat/qwen3.5:9b` · condition `C3` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

## 8. `fcommerce-0002` — `missing_output` (2×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/fcommerce_C0.json` · model `ollama_chat/qwen3.5:9b` · condition `C0` · trial 0
  - `results/ablation-normalized/fcommerce_C1.json` · model `ollama_chat/qwen3.5:9b` · condition `C1` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

## 9. `fcommerce-0003` — `missing_output` (2×)

- Category: **judge/regex blind spot (required-output matching)**
- Task exists in active v5.0 taskset: **True**
- Evidence runs:
  - `results/ablation-normalized/fcommerce_C1.json` · model `ollama_chat/qwen3.5:9b` · condition `C1` · trial 0
  - `results/ablation-normalized/fcommerce_C3.json` · model `ollama_chat/qwen3.5:9b` · condition `C3` · trial 0
- Proposed action (reviewer to confirm):
  - [ ] Inspect task wording / oracle for ambiguity
  - [ ] Inspect judge regex / required-output matching for a blind spot
  - [ ] Decide: no change / task patch / scorer patch
  - [ ] If patched: bump version to v5.1.0 and re-run the comparator

