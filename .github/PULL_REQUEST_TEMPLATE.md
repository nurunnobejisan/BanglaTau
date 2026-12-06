## Summary

<!-- 2-3 sentences: what changed and why. -->

## Type of change

- [ ] `feat` — new task, domain, metric or CLI command
- [ ] `fix` — bug fix (link the issue)
- [ ] `docs` — documentation only
- [ ] `test` — tests only
- [ ] `ci` / `build` — automation and tooling

## Checklist

- [ ] `uv run pytest -q` passes
- [ ] `uv run ruff check .` and `uv run mypy banglatau` pass
- [ ] `uv run banglatau oracle --all` passes (required for task/domain changes)
- [ ] `uv run banglatau verify-taskset v1.0` passes
- [ ] `uv run python scripts/check_blocklist.py` passes
- [ ] All names, brands and phone numbers are synthetic (`01000000xxx`)
- [ ] No measured model numbers are claimed without a checked-in `results/*.json`

## Change to benchmark semantics

<!-- Hash format, reward rule, condition matrix or scoring: explain and justify. -->
