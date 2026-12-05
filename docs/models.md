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

Offline, deterministic runs need no keys:

```bash
uv run banglatau run --domain mfs --agent mock/perfect --user mock/user \
  --condition banglish-user --trials 4 --dry-run --out /tmp/mock-mfs.json
uv run banglatau score /tmp/mock-mfs.json
```

## Submitting results

1. Run all conditions with the same model pair and trial count.
2. Keep the generated `results/*.json` files; they contain the hashes and task ids.
3. Open a [model results issue](https://github.com/nurunnobejisan/BanglaTau/issues/new/choose) with the model ids, conditions, trial count and a link to the result files.
4. Do not paste API keys or raw customer-style prompts into the issue.

The [leaderboard](leaderboard.md) is built only from checked-in `results/*.json`;
unmeasured cells stay visibly empty.
