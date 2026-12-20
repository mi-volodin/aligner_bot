FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project --no-dev

COPY src/ src/
RUN uv sync --frozen --no-dev --no-editable


FROM python:3.12-slim-bookworm

WORKDIR /app

COPY --from=builder /app/.venv /app/.venv
COPY changelog.txt ./

ENV PATH="/app/.venv/bin:$PATH" \
    DB_PATH="/app/data/aligner.db" \
    CHANGELOG_PATH="/app/changelog.txt"

VOLUME ["/app/data"]

CMD ["aligner-bot"]
