# Running models

BanglaTau uses [LiteLLM](https://docs.litellm.ai/) model ids, passed on the
command line. There is no `config/models.json` file to edit: the id you pass is
the model the runner calls.

```bash
uv sync --python 3.12 --extra dev --extra litellm
export OPENAI_API_KEY=...         # or the key for your chosen provider

uv run banglatau run --domain mfs --agent openai/<model> --user anthropic/<model> \
  --condition banglish-user --trials 4
```

Provider keys are read from the environment by LiteLLM; never commit them.

## Launch defaults

- **Scope:** launch results use the frozen `v1.0` core, conditions `C0`–`C3`.
  Other conditions are experimental.
- **Budget:** the default guard is `$50`. An explicit `--budget` wins, then
  `BANGLATAU_BUDGET_USD`, then the `$50` default. A `$5` cap truncates the
  3,072-episode core matrix.
- **Simulator:** real runs without `--user` use the pinned reference simulator
  `openai/gpt-4.1-mini`. Every result records `user_model`,
  `user_model_source`, and `user_model_pinned`.
- **Trials:** use `--trials 4` for `pass^4`; a single trial is a smoke test.
- **Execution:** `C11`/`C15`/`C18` refuse to run on the host unless the process
  is inside the offline container or `BANGLATAU_ALLOW_HOST_EXECUTION=1` is set.
  The latter is for development only and is not launch-eligible.

## Local Ollama models (`v2.1+`)

Local Ollama models (`ollama/<model>` or `ollama_chat/<model>`) enforce
`num_ctx >= 16384` (configurable via `BANGLATAU_OLLAMA_NUM_CTX`), record
`thinking_mode` (`on` / `off`), and capture `agent_model_digest` from
`ollama list` in result JSON provenance:

```bash
BANGLATAU_OLLAMA_NUM_CTX=16384 uv run banglatau run --domain mfs \
  --agent ollama/qwen2.5:7b --user ollama/qwen2.5:7b \
  --condition banglish-user --trials 1
```

## Mock mode

Offline, deterministic runs need no keys. Mock/dry runs are excluded from the
leaderboard:

```bash
uv run banglatau run --domain mfs --agent mock/perfect --user mock/user \
  --condition banglish-user --trials 4 --dry-run --out /tmp/mock-mfs.json
uv run banglatau score /tmp/mock-mfs.json
```

If `--user` is omitted for a real agent, the runner uses the pinned reference
simulator rather than silently falling back to `mock/user`.

## Submitting results

1. Run all conditions with the same model pair and trial count.
2. Keep the generated `results/*.json` files; they contain the hashes and task ids.
3. Open a [model results issue](https://github.com/nurunnobejisan/BanglaTau/issues/new/choose) with the model ids, conditions, trial count and a link to the result files.
4. Do not paste API keys or raw customer-style prompts into the issue.

The [leaderboard](leaderboard.md) is built only from checked-in `results/*.json`;
unmeasured cells stay visibly empty.
