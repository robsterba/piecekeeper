#!/bin/sh
# One image, two roles: "api" (migrate + serve) or "worker" (procrastinate).
set -e

role="${1:-api}"

if [ "$role" = "api" ]; then
  echo "Running database migrations..."
  alembic upgrade head
  echo "Starting API server..."
  exec uvicorn app.main:app --host 0.0.0.0 --port 8000
elif [ "$role" = "worker" ]; then
  echo "Starting background worker..."
  exec procrastinate -a app.worker.procrastinate_app worker
else
  exec "$@"
fi
