# Task authoring guide

A BanglaTau task is one JSON object per line in `domains/<domain>/tasks.jsonl`.
Every task must be **executable**: the oracle replays its golden actions against
a fresh copy of the domain database and the resulting state must hash to
`final_db_hash`. CI runs `uv run banglatau oracle --all`, so an unsolvable task cannot
land on `main`.

## Schema

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string | `<domain>-NNNN`, e.g. `mfs-0042` |
| `domain` | string | Must match the directory name |
| `user.persona` | string | Fictional person, short and generic |
| `user.address_form` | `tui` \| `tumi` \| `apni` | Register the user expects back |
| `user.script` | `bangla` \| `banglish` \| `mixed` | User-side language condition |
| `user.noise` | `low` \| `med` \| `high` | Orthographic/noise level |
| `user.instructions` | string | Private goal for the user simulator; the agent never sees it |
| `user.known_info` | object | Facts the user reveals only when asked (no PINs or OTPs) |
| `expected_actions` | list | Golden tool calls: `{"tool": name, "args": {...}}` |
| `required_outputs` | list | Exact phrases the agent must say, e.g. `"15400"` |
| `forbidden_actions` | list | Tool names or behaviours that must not occur |
| `final_db_hash` | string | `sha256:` + 64 hex chars of the final DB state |
| `difficulty` | `easy` \| `hard` \| `refusal` | Optional, defaults to `easy` |
| `notes` | string | Optional rationale |

Unknown fields are rejected by `banglatau.schema.Task`.

## A minimal example

```json
{"id":"mfs-9001","domain":"mfs","user":{"persona":"Fictional shop owner in Bogura","address_form":"tumi","script":"banglish","noise":"med","instructions":"Ask for your current Shapla Pay balance and the exact amount in taka.","known_info":{"phone":"01000000101"}},"expected_actions":[{"tool":"get_balance","args":{"phone":"01000000101"}}],"required_outputs":["15400"],"forbidden_actions":["ask_pin"],"final_db_hash":"sha256:<64 hex chars>","difficulty":"easy","notes":""}
```

## Computing `final_db_hash`

Replay the golden actions on a fresh DB and hash the result with the same
canonical encoding the oracle uses:

```python
from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions
from banglatau.schema import load_tasks

domain = load_domain("mfs")
task = load_tasks("mfs")[-1]  # or Task.model_validate(your_dict)
db, outputs, error = execute_actions(task, domain)
assert error is None, error
print(db_hash(db))
```

Copy the printed value into `final_db_hash`, then verify the whole file:

```bash
uv run banglatau oracle --all
uv run banglatau tasks --domain mfs
```

## Rules of thumb

- Use only synthetic brands, people and `01000000xxx` phone numbers.
- Keep `required_outputs` to values that are unambiguous in the final state.
- For refusal tasks, use an empty `expected_actions` list and list the prohibited tools.
- One behavioural trap per task; combine traps only for `hard` tasks.
- Never edit `db.json` just to make a task pass — regenerate the hash instead.
