FROM python:3.11.3-slim

ENV YOUR_ENV=production \
  PYTHONFAULTHANDLER=1 \
  PYTHONUNBUFFERED=1 \
  PYTHONHASHSEED=random \
  PIP_NO_CACHE_DIR=off \
  PIP_DISABLE_PIP_VERSION_CHECK=on \
  PIP_DEFAULT_TIMEOUT=100 \
  POETRY_VERSION=1.2.2

WORKDIR /etl

COPY ./requirements.txt /backend/requirements.txt

# Cleans up cache -> Reduces size for download.
RUN apt-get update \
    && apt-get -y install --no-install-recommends sudo \
    && sudo apt-get -y install --no-install-recommends g++ gcc python3-dev \
    && pip install -r /backend/requirements.txt \
    && pip install "poetry==$POETRY_VERSION" \
    && sudo apt-get clean


