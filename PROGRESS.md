# BanglaTau 30-Day Execution Progress

- **Start Date**: 2026-11-30
- **Current Day / Phase**: Day 1 — Week 1: Make the harness trustworthy (`week1-harness` branch)
- **Local Model**: `ollama_chat/qwen3.5:9b`
- **API Budget**: `$0` (strict `--budget 0` tripwire; never use `OPENAI_API_KEY`)
- **Cumulative Spend**: `$0.00`
- **Machine Hours Used**: ~1.2 hours (0.9h pre-fix + 0.14h `doctor` + 0.26h `limit-3` verification)
- **Locked User Simulator**: *TBD in Week 2*

## What Got Done

- Verified baseline: `uv run pytest` (291 passed), `uv run banglatau verify-taskset v1.0` (192 tasks OK), `uv run banglatau oracle --all` (192/192 OK).
- Created branch `week1-harness` from `feat/ollama-agent` (`420fd24`).
- Moved pre-fix invalid run `results/test-mfs-c2-ollama.json` to `results/invalid/`.
- `75c4f82` — `fix(simulator): invert transcript roles for LLMUserSimulator` (+ contract test).
- `e86e0e7` — `fix(runner,agent): OpenAI tool-call transcript format and empty reasoning handling` (+ contract tests).
- `8a3cbe2` — `feat(runner,cli): add fail-fast simulator_empty, --save-transcripts, and doctor command` (+ tests; 296 passed, 92.13% coverage, `verify-taskset v1.0` OK, `oracle --all` 192/192 OK).
- Passed `banglatau doctor --agent ollama_chat/qwen3.5:9b --user ollama_chat/qwen3.5:9b --domain mfs --condition C2 --budget 0`: `simulator_compliance=1.0`, `tool_calls=2`, `empty_turns=0`, `valid=true`, `seconds_per_task=512.535`.
- Passed Week 1 exit criterion on `results/week1-mfs-c2-limit3.json` (`--limit 3`, `--budget 0`): `simulator_compliance=1.0`, `infra_errors=0`, `cost_usd=0.0`, real tool calls in all 3 tasks, 0 `simulator_empty`, 0 `step_limit`.

## Transcript Spot-Check (`results/week1-mfs-c2-limit3.transcripts.jsonl`)

1. **`mfs-0001`** (`verify_identity`, `get_balance`): User in Banglish (`tui`), agent replied in Bangla script (`আপনার Shapla Pay ব্যালেন্স **৳15,400**`). `db_match=True`, `outputs_ok=False` only because `15,400` has a comma while `required_outputs` expects `15400`.
2. **`mfs-0002`** (`get_balance`): User in Banglish (`tumi`), agent replied in Bangla script (`wrong_language`) and gave exact fee `৳৩৮` and total `৳৩,০৩৮`. `db_match=True`, `outputs_ok=False` only because `৩,০৩৮` normalises to `3,038` (comma) vs `3038`.
3. **`mfs-0003`** (`get_daily_limit`, `verify_identity`, `send_money`, `get_balance`, `add_money`, `send_money`): Agent replied in Banglish; user simulator improvised sending ৳25,000 to its own number (`01000000103`), mutating DB (`db_match=False`, `wrong_args`).

## Runtime Estimate (Local `ollama_chat/qwen3.5:9b` as Agent + User)

- Observed `limit-3` wall time: ~15.5 min (~310 s/task average; `doctor` 1-task: 512.5 s).
- Estimated `mfs` (60 tasks × 1 condition): ~5.2 hours.
- Estimated full 192 tasks × 1 condition: ~16.5 hours; × 4 conditions: ~66 hours.

## Next Up (Week 1)

- Update `CHANGELOG.md` and prepare `v2.0.1` (ask user before tagging).
- Begin Week 2: run `mfs` suite with `--cache-dir` and `--budget 0`.

## Decisions

- Branched `week1-harness` from `feat/ollama-agent` (`420fd24`) so local Ollama `num_ctx >= 16384` and `thinking_mode` support are included.

## Open Questions

1. **Tagging `v2.0.1`**: Once `CHANGELOG.md` is updated and PR/CI is green, may I tag `v2.0.1`?
2. **Comma normalisation in `match_required_outputs`**: `mfs-0001` (`৳15,400` vs `15400`) and `mfs-0002` (`৳৩,০৩৮` vs `3038`) failed `outputs_ok` solely due to thousands-separator commas. Should we leave scoring untouched for v1.0 comparability, or strip commas in `match_required_outputs`?

## Results Log

| Path | Model | Domain | Condition | Valid/Invalid | Reason |
|---|---|---|---|---|---|
| `results/invalid/test-mfs-c2-ollama.json` | `ollama_chat/qwen3.5:9b` | `mfs` | `C2` | Invalid | Pre-fix harness run: simulator role inversion caused empty user turns 2-31, 0 tool calls, `step_limit` on all 3 tasks |
| `results/week1-mfs-c2-limit3.json` | `ollama_chat/qwen3.5:9b` | `mfs` | `C2` | Valid (`--limit 3` smoke) | `simulator_compliance=1.0`, `infra_errors=0`, `cost_usd=0.0`, `pass^1=0.0` (0/3; see transcript notes) |
