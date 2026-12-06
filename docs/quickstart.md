# Quickstart

```bash
uv sync --python 3.12 --extra dev
uv run banglatau oracle --all
uv run banglatau verify-taskset v1.0
uv run banglatau run --domain mfs --condition C2 --agent mock/perfect --user mock/user --trials 1 --dry-run
uv run banglatau leaderboard build
```

See the [README](../README.md) for the full condition matrix and metrics.
