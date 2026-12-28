# The API as a container image. Build it from the project folder.

FROM python:3.13-slim-trixie AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/
ENV UV_PYTHON_DOWNLOADS=0 UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_NO_DEV=1
WORKDIR /app
# The packages change less often than the code, so they get a layer of their own.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY src ./src
RUN uv sync --locked

FROM python:3.13-slim-trixie
# The database driver needs these.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libltdl7 libkrb5-3 libgssapi-krb5-2 \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --system --uid 10001 --no-create-home app
WORKDIR /app
COPY --from=builder /app/.venv ./.venv
COPY src ./src
COPY output/snapshot.json ./output/snapshot.json
# Shown by /health, so that a deployment can check that the new version is the one that answers.
ARG COMMIT=unknown
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 COMMIT=$COMMIT
# Linux otherwise keeps freed memory apart for every thread. With several of the largest files at once,
# the API then ran out of its 512 MB.
ENV MALLOC_ARENA_MAX=2
USER 10001
EXPOSE 8000
# One process, because uploads are analyzed one at a time to stay within the memory.
CMD ["uvicorn", "--factory", "manufacturing_data_intelligence.api.app:create_app", "--host", "0.0.0.0", "--port", "8000"]
