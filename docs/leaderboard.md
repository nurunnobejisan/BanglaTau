# Leaderboard

> **Current state:** the only populated row is a genuine 3-task Ollama smoke
> baseline. No full model matrix or human validation exists yet. Unmeasured
> cells must stay visible; do not fill them with placeholders.

The leaderboard is built only from real run files in `results/`. Dry runs and
mock agents/users are excluded: the runner marks results from any mock spec as
`dry_run: true`, even when `--dry-run` was not passed.

Build both the Markdown table (`results/LEADERBOARD.md`), JSON feed
(`leaderboard/data/banglatau-data.json`), and static web UI
(`leaderboard/site/index.html`) with:

```bash
uv run banglatau leaderboard build
```
