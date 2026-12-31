#!/usr/bin/env bash
# Starts SignMyWorld. Installs and builds only what is missing or out of date.
# Usage: ./start.sh            (or PORT=9000 ./start.sh)
set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8000}"
export PIPENV_VENV_IN_PROJECT=1

for tool in pipenv node npm; do
  if ! command -v "$tool" >/dev/null; then
    echo "$tool is not installed. See \"Run it\" in README.md." >&2
    exit 1
  fi
done

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env. Services without a key there run as mocks."
fi

if [ ! -f .venv/.synced ] || [ Pipfile.lock -nt .venv/.synced ]; then
  echo "Installing Python packages..."
  pipenv sync --dev
  touch .venv/.synced
fi

if [ ! -f frontend/node_modules/.synced ] || [ frontend/package-lock.json -nt frontend/node_modules/.synced ]; then
  echo "Installing frontend packages..."
  npm --prefix frontend ci
  touch frontend/node_modules/.synced
fi

# Rebuild when any frontend file is newer than the last build.
if [ ! -f frontend/dist/index.html ] ||
  [ -n "$(find frontend -path frontend/node_modules -prune -o -path frontend/dist -prune -o -type f -newer frontend/dist/index.html -print)" ]; then
  echo "Building the frontend..."
  npm --prefix frontend run build
fi

echo "SignMyWorld: http://localhost:$PORT  (Ctrl+C stops it)"
exec pipenv run uvicorn app.main:app --app-dir backend --port "$PORT"
