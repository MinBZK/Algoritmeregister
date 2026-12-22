# Build context is the repository root: docker build -f backend/Dockerfile .
#
# Stage 1 reproduces what used to be a pre-built base image. It is kept as a
# separate stage so Docker caches the (slow) torch install independently of the
# application source.
FROM python:3.13-slim AS base

ENV PYTHONFAULTHANDLER=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=random \
    PIP_NO_CACHE_DIR=off \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_DEFAULT_TIMEOUT=100 \
    UV_COMPILE_BYTECODE=1 \
    UV_PROJECT_ENVIRONMENT="/opt/venv" \
    UV_HTTP_TIMEOUT=300
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /backend

RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends \
       ca-certificates g++ gcc libpq-dev libpq5 python3-dev \
    && rm -rf /var/lib/apt/lists/* \
    && pip install uv \
    && python -m venv /opt/venv

COPY backend/uv.lock backend/pyproject.toml /backend/
RUN uv sync --frozen --no-dev --no-install-project \
    && apt-get purge -y --auto-remove g++ gcc libpq-dev python3-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && find /opt/venv -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true \
    && find /opt/venv -name "*.pyc" -delete 2>/dev/null || true \
    && rm -rf /tmp/* /root/.cache/*

# --------------------------------------------------------------------------
FROM base AS app

RUN mkdir -p /mnt/credentials
WORKDIR /backend

COPY backend/app /backend/app
COPY backend/alembic /backend/alembic
COPY backend/common /backend/common
COPY backend/scripts /backend/scripts
COPY backend/etl /backend/etl
COPY backend/alembic.ini /backend/alembic.ini
COPY backend/start.sh /backend/start.sh


ENV PYTHONPATH="/opt/venv/lib/python3.13/site-packages"

RUN groupadd -r nonroot \
    && useradd -r -g nonroot nonroot \
    && chown -R nonroot:nonroot /backend \
    && chmod 755 /backend/start.sh

USER nonroot
EXPOSE 8000
CMD ["./start.sh"]
