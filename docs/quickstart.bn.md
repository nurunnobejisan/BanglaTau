# দ্রুত শুরু

```bash
uv sync --python 3.12 --extra dev
uv run banglatau oracle --all
uv run banglatau verify-taskset v1.0
uv run banglatau run --domain mfs --condition C2 --agent mock/perfect --user mock/user --trials 1 --dry-run --out /tmp/mock-mfs.json
uv run banglatau score /tmp/mock-mfs.json
uv run banglatau leaderboard build
```

সম্পূর্ণ শর্ত-ম্যাট্রিক্স এবং মূল্যায়নের মেট্রিক্স দেখতে [README.md](../README.md) দেখুন।
