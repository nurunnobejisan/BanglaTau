# Contributing to BanglaTau

Contributions are welcome! Please open an issue first before starting large architectural changes, or pick up an open [`good first issue`](https://github.com/nurunnobejisan/BanglaTau/labels/good%20first%20issue).

## Local Development Setup

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git
cd BanglaTau
uv sync --python 3.12 --extra dev
```

Run the full verification suite before opening a PR:

```bash
uv run ruff check .
uv run mypy banglatau
uv run python scripts/check_blocklist.py
uv run pytest -m "not slow" --cov=banglatau --cov-report=term --cov-fail-under=85
uv run banglatau oracle --all
uv run banglatau verify-taskset v1.0
uv run python scripts/train/decontam.py --report train/DECONTAM_REPORT.md
```

## Good First Issues

- Add 10 Banglish spelling variants to `banglatau/realism/lexicon.py` (for new taskset versions; keep `v1.0` frozen).
- Write 5 synthetic tasks for a domain (`domains/<domain>/tasks.jsonl` in new taskset versions) and verify with `uv run banglatau oracle --all`.
- Translate a documentation page into Bangla.
- Submit validated model evaluation runs (`results/*.json`).

## Frozen Taskset Rule

Taskset **v1.0** (`eval/v1.0/manifest.json` and `banglatau/tasksets/v1.0/manifest.json`) is frozen. Never edit frozen `v1.0` files or hashes; add new tasks or domains in versioned manifests (`v2.0+`).

## PR Guidelines

1. Keep all brands, accounts, phone numbers (`01000000xxx`), and data strictly synthetic (`uv run python scripts/check_blocklist.py`).
2. Never commit real API keys or `.env` files (use `.env.example` as a reference).
3. Ensure `ruff`, `mypy`, `pytest` (≥ 85% coverage), `uv run banglatau oracle --all`, and `uv run banglatau verify-taskset v1.0` pass.
4. Never fabricate benchmark numbers; every metric must derive from repository files or verified runs in `results/`.

## Code of Conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
