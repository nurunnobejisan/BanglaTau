# Leaderboard

The leaderboard is built only from real run files in `results/`. Dry runs and
mock agents/users are excluded: the runner marks results from any mock spec as
`dry_run: true`, even when `--dry-run` was not passed.

Build both the Markdown table (`results/LEADERBOARD.md`), JSON feed
(`leaderboard/data/banglatau-data.json`), and static web UI
(`leaderboard/site/index.html`) with:

```bash
uv run banglatau leaderboard build
```
