FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim


ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml .

RUN uv sync --frozen --no-install-project || uv sync --no-install-project

COPY main.py .

# Відкриваємо порт
EXPOSE 65432

ENV PATH="/app/.venv/bin:$PATH"

CMD ["uv", "run", "main.py"]