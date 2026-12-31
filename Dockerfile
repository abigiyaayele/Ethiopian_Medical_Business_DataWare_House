FROM python:3.12-slim

RUN pip install --no-cache-dir "uv>=0.9,<1"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"
WORKDIR /app

# Dependencies change less often than the code, so they get their own layer.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project

COPY src ./src
COPY dbt ./dbt
COPY data ./data
RUN uv sync --locked --no-dev --no-editable \
    && useradd --create-home app \
    && mkdir -p reports \
    && chown -R app reports dbt

USER app
CMD ["medwarehouse", "run"]
