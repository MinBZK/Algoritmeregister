#! /usr/bin/env bash

# A failed migration must stop the container, so the pod never becomes Ready.
set -e

# Run migrations
alembic -c alembic.ini upgrade head

# Start the backend server
uvicorn app.main:app --host 0.0.0.0 --port 8000
