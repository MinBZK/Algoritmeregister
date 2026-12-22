# Run this Dockerfile from the backend directory
FROM python:3.13-slim

ENV YOUR_ENV=production \
  PYTHONFAULTHANDLER=1 \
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

# Runtime dependencies (no curl — avoids libcurl/gnutls/libssh2; not used at runtime) and
# build dependencies (needed to compile Python packages like psycopg2, torch; removed again
# below once `uv sync` has finished with them).
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends \
    ca-certificates \
    g++ \
    gcc \
    libpq-dev \
    libpq5 \
    python3-dev \
    && rm -rf /var/lib/apt/lists/* \
    && pip install uv \
    && python -m venv /opt/venv

# Install Python dependencies into /opt/venv (scripts land in /opt/venv/bin/)
COPY ./uv.lock /backend/uv.lock
COPY ./pyproject.toml /backend/pyproject.toml

# Install dependencies, then remove build dependencies and Python build artefacts
# again to reduce image size.
RUN uv sync --frozen --no-dev --no-install-project \
    && apt-get purge -y --auto-remove g++ gcc libpq-dev python3-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && find /opt/venv -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true \
    && find /opt/venv -name "*.pyc" -delete 2>/dev/null || true \
    && rm -rf /tmp/* /root/.cache/*
