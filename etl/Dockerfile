# Build context is the repository root: docker build -f etl/Dockerfile .
FROM python:3.11-slim

ENV PYTHONFAULTHANDLER=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=random \
    PIP_NO_CACHE_DIR=off \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_DEFAULT_TIMEOUT=100 \
    UV_PROJECT_ENVIRONMENT="/usr/local/"

WORKDIR /etl

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential gcc g++ python3-dev libpq-dev libffi-dev libssl-dev ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY etl/uv.lock etl/pyproject.toml /etl/
RUN pip install --upgrade pip uv \
    && uv sync --no-dev --no-install-project

COPY etl/app /etl/app
COPY etl/common /etl/common
COPY etl/start.sh /etl/start.sh

RUN groupadd -r nonroot \
    && useradd -r -g nonroot nonroot \
    && chown -R nonroot:nonroot /etl \
    && chmod 755 /etl/start.sh

USER nonroot
EXPOSE 8000
CMD ["./start.sh"]
