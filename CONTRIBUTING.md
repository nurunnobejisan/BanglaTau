# Contributing to BanglaTau

Contributions are welcome! Please open an issue first before starting large architectural changes, or pick up an open [`good first issue`](https://github.com/nurunnobejisan/BanglaTau/labels/good%20first%20issue).

## Local Development Setup

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git
cd BanglaTau
uv venv --python 3.12 .venv
uv pip install -e ".[dev]"
```

Run the full verification suite before opening a PR:

```bash
uv run ruff check .
uv run mypy banglatau
uv run python scripts/check_blocklist.py
uv run pytest --cov=banglatau --cov-report=term --cov-fail-under=85
uv run banglatau oracle --all
uv run banglatau verify-taskset v1.0
```

## Good First Issues

- Add 10 Banglish spelling variants to `banglatau/realism/lexicon.py`.
- Write 5 synthetic tasks for a domain (`domains/<domain>/tasks.jsonl`) and verify with `banglatau oracle --all`.
- Translate a documentation page into Bangla.
- Submit validated model evaluation runs (`results/*.json`).

## PR Guidelines

1. Keep all brands, accounts, phone numbers (`01000000xxx`), and data strictly synthetic.
2. Never commit real API keys or `.env` files (use `.env.example` as a reference).
3. Ensure `ruff`, `mypy`, `pytest` (≥ 85% coverage), and `banglatau oracle --all` pass.

## Code of Conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
