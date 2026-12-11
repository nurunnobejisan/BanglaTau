FROM python:3.12-slim AS builder

# Install uv
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

# Create app directory
WORKDIR /app

# Copy package metadata, dependency files, and source/domains required for wheel build
COPY pyproject.toml uv.lock README.md LICENSE LICENSE-DATA ./
COPY banglatau/ /app/banglatau/
COPY domains/ /app/domains/
COPY sql/ /app/sql/
COPY scripts/ /app/scripts/

# Install dependencies in locked mode, no dev, no editable, with litellm extra
RUN uv sync --locked --no-dev --no-editable --extra litellm

# Runtime stage
FROM python:3.12-slim

# Create non-root user
RUN groupadd -g 10001 banglatau && useradd -u 10001 -g banglatau -m banglatau

# Copy .venv from builder
COPY --from=builder /app/.venv /app/.venv

# Set environment. Shell/OS/meta conditions are fail-closed unless the
# operator starts this image with ``--network none`` and explicitly sets
# ``BANGLATAU_SANDBOX_MODE=container``. The offline compose profile does both.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LITELLM_LOCAL_MODEL_COST_MAP=True \
    HOME=/tmp

LABEL org.opencontainers.image.title="BanglaTau" \
      org.opencontainers.image.description="Executable Bangla/Banglish agent benchmark" \
      org.opencontainers.image.version="21.0.0" \
      org.opencontainers.image.licenses="MIT"

# Create workspace dir for results
RUN mkdir -p /workspace/results && chown 10001:10001 /workspace/results

# Work as non-root user
USER 10001:10001

ENTRYPOINT ["banglatau"]
CMD ["--help"]
