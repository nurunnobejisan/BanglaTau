# BanglaTau v5.0 · HuggingFace Spaces

Lightweight Space for **trajectory inspection**, **single-task demos**, and
**side-by-side blind comparison + Elo**. No API keys, no paid models, $0 cost.

## Run locally

```bash
# pure-Python helpers (no FastAPI needed)
uv run python -c "import spaces.app as a; print(a.render_index())"

# full FastAPI app (requires `fastapi`, `uvicorn`; see requirements.txt)
uv pip install -r spaces/requirements.txt
uvicorn spaces.app:app --reload
```

## Data

Reads `web/public/data/banglatau-data.json` (signed bundle) or `spaces/banglatau-data.json`.
Nothing is fabricated; unmeasured cells are null.

## Endpoints

- `GET /trajectories`
- `GET /tasks`
- `GET /demo?task_id=...&domain=...`
- `POST /blind_compare` `{model_a, model_b, task_id}`
- `POST /elo` `[{a,b,winner}]`
