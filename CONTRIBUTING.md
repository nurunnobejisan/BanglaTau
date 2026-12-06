# Contributing to BanglaTau

Contributions are welcome! Please open an issue first before starting large architectural changes, or pick up an open [`good first issue`](https://github.com/nurunnobejisan/BanglaTau/labels/good%20first%20issue).

## Local Development Setup

```bash
git clone https://github.com/nurunnobejisan/BanglaTau.git
cd BanglaTau
uv sync --python 3.12 --extra dev
```

Every CLI command below is run through `uv run` (the project environment), e.g. `uv run banglatau oracle --all`.

Run the full verification suite before opening a PR (this is exactly what CI runs):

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

- Add 10 Banglish spelling variants to `banglatau/realism/lexicon.py`.
- Write 5 synthetic tasks for a domain (`domains/<domain>/tasks.jsonl`) and verify with `uv run banglatau oracle --all`.
- Translate a documentation page into Bangla.
- Submit validated model evaluation runs (`results/*.json`; see [docs/baselines.md](docs/baselines.md)).

## Frozen taskset

Taskset **v1.0** (`banglatau/tasksets/v1.0/manifest.json`) is frozen. Do not edit `domains/*/tasks.jsonl`, `db.json`, policies or `tools.py` for the shipped domains: any change alters the manifest hashes and `final_db_hash` values and makes `uv run banglatau verify-taskset v1.0` fail. New or changed tasks belong in a new taskset version.

## PR Guidelines

1. Keep all brands, accounts, phone numbers (`01000000xxx`), and data strictly synthetic; `uv run python scripts/check_blocklist.py` must pass.
2. Never commit real API keys or `.env` files (use `.env.example` as a reference).
3. Ensure `ruff`, `mypy`, `pytest` (≥ 85% coverage), `uv run banglatau oracle --all` and `uv run banglatau verify-taskset v1.0` pass.
4. Never fabricate benchmark numbers: every figure in docs must come from a file in `results/` or from a command's real output.

## Code of Conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
