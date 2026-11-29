FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock README.md LICENSE LICENSE-DATA ./
COPY banglatau ./banglatau
COPY domains ./domains

RUN uv sync --locked --no-dev --no-editable --extra litellm \
    && useradd --create-home --uid 1000 banglatau \
    && mkdir -p /app/results \
    && chown -R banglatau:banglatau /app

ENV PATH="/app/.venv/bin:$PATH"
USER banglatau

ENTRYPOINT ["banglatau"]
CMD ["--help"]
