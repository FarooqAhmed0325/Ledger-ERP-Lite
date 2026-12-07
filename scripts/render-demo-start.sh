#!/usr/bin/env bash
set -Eeuo pipefail

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings.demo}"
export DB_ENGINE="sqlite"
export SQLITE_PATH="${SQLITE_PATH:-/tmp/ledger-erp-demo.sqlite3}"
export BACKEND_URL="${BACKEND_URL:-http://127.0.0.1:8000}"
export TRUST_PROXY="true"

mkdir -p "$(dirname "$SQLITE_PATH")"
# The free Render filesystem is ephemeral. Always start with clean, fabricated
# records so the demo remains predictable and never looks like persistent ERP data.
rm -f "$SQLITE_PATH" "$SQLITE_PATH-wal" "$SQLITE_PATH-shm"

cd /app/backend
python manage.py migrate --noinput
python manage.py bootstrap_public_demo

gunicorn config.wsgi:application \
  --bind 127.0.0.1:8000 \
  --workers 1 \
  --threads 2 \
  --timeout 90 \
  --access-logfile - \
  --error-logfile - &
GUNICORN_PID=$!

cd /app/frontend
HOSTNAME=0.0.0.0 PORT="${PORT:-10000}" node server.js &
NEXT_PID=$!

stop_services() {
  kill "$GUNICORN_PID" "$NEXT_PID" 2>/dev/null || true
  wait "$GUNICORN_PID" 2>/dev/null || true
  wait "$NEXT_PID" 2>/dev/null || true
}
trap stop_services EXIT INT TERM

set +e
wait -n "$GUNICORN_PID" "$NEXT_PID"
status=$?
set -e
exit "$status"
