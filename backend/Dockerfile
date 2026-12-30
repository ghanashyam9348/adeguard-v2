FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev --no-editable

RUN useradd --no-create-home app
USER app
EXPOSE 8000
# The app logs requests itself. Uvicorn's access log would add query strings, i.e. search terms.
# Cloud Run supplies PORT. Migrations are a separate step: replicas must not race on them.
CMD ["sh", "-c", "exec uvicorn adeguard.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
