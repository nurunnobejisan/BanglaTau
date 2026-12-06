# Leaderboard

The leaderboard is built only from real run files in `results/`. Dry runs and
mock agents/users are excluded: the runner marks results from any mock spec as
`dry_run: true`, even when `--dry-run` was not passed. Run:

```bash
uv run banglatau leaderboard build
```

This writes `results/leaderboard.json`, `results/LEADERBOARD.md`, and the static
site at `leaderboard/site/index.html` (which includes an honest empty state when
no validated runs exist yet).
