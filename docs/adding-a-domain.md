# Adding a domain

A domain is a self-contained directory under `domains/`. The MFS domain is the
smallest reference implementation.

## Checklist

1. **Create `domains/<name>/db.json`.** Plain JSON object holding the entire initial state. Tools receive a deep copy (`Domain.fresh_db()`), so they can mutate it freely.
2. **Create `tools.py`.** Export `READ` and `WRITE` registries of `ToolSpec` objects built with the `@tool(...)` decorator from `banglatau.domain_api`. Each tool is `fn(db, args) -> dict`; `args` must be annotated with a Pydantic model.
   - Tools must be deterministic: no network, clock or randomness.
   - Provide both `description` and `description_bn` — C3 ablates schema language.
3. **Write `policy.en.md` and `policy.bn.md`.** The agent must be able to solve tasks from these policies alone. Keep them consistent; contradictions make tasks unsolvable.
4. **Write `tasks.jsonl`.** At least 50 tasks is the project target. Follow [the task authoring guide](task-authoring.md) and compute each `final_db_hash` by replaying golden actions.
5. **Register the domain** in `banglatau.domains.DOMAINS` and add a row to the README domain table.
6. **Add tests** under `tests/` covering every tool's happy path, policy boundary and error path.
7. **Verify:**

```bash
uv run banglatau oracle --domain <name>
uv run banglatau oracle --all
uv run pytest -q
uv run ruff check .
uv run mypy banglatau
```

## Data statement

All brands, people, accounts and transactions must be fictional. Phone numbers
use the reserved `01000000xxx` pattern; no real policy documents or customer
conversations belong in a domain directory.
