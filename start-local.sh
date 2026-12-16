#!/usr/bin/env bash
# Local macOS launcher for Wait Ko Bolo NO (WKBN)
# Starts Django backend (127.0.0.1:8000) and React + Vite frontend cleanly together.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
PYTHON_BIN="$BACKEND_DIR/.venv/bin/python"

if [ ! -x "$PYTHON_BIN" ]; then
  echo "Error: Python virtual environment not found at $BACKEND_DIR/.venv" >&2
  echo "Run: cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo "Error: Frontend dependencies not installed in $FRONTEND_DIR/node_modules" >&2
  echo "Run: cd frontend && npm install" >&2
  exit 1
fi

if ! "$PYTHON_BIN" -c "import django, rest_framework, corsheaders" >/dev/null 2>&1; then
  echo "Error: Missing Python backend packages. Run: $BACKEND_DIR/.venv/bin/pip install -r $BACKEND_DIR/requirements.txt" >&2
  exit 1
fi

if [ ! -f "$BACKEND_DIR/.env" ] && [ -f "$BACKEND_DIR/.env.example" ]; then
  cp -n "$BACKEND_DIR/.env.example" "$BACKEND_DIR/.env"
  echo "Created backend/.env from .env.example"
fi

if [ ! -f "$FRONTEND_DIR/.env" ]; then
  echo "VITE_API_BASE_URL=http://127.0.0.1:8000" > "$FRONTEND_DIR/.env"
  echo "Created frontend/.env pointing to http://127.0.0.1:8000"
fi

echo "Running Django system checks..."
(cd "$BACKEND_DIR" && "$PYTHON_BIN" manage.py check)

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  echo ""
  echo "Shutting down WKBN local servers..."
  if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" >/dev/null 2>&1; then
    kill "$FRONTEND_PID" >/dev/null 2>&1 || true
    wait "$FRONTEND_PID" >/dev/null 2>&1 || true
  fi
  if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" >/dev/null 2>&1; then
    kill "$BACKEND_PID" >/dev/null 2>&1 || true
    wait "$BACKEND_PID" >/dev/null 2>&1 || true
  fi
  echo "Local servers stopped cleanly."
}

trap cleanup INT TERM EXIT

echo "Starting Django backend at http://127.0.0.1:8000 ..."
(cd "$BACKEND_DIR" && exec "$PYTHON_BIN" manage.py runserver 127.0.0.1:8000) &
BACKEND_PID=$!

echo "Starting React + Vite frontend (preferred http://127.0.0.1:5173) ..."
(cd "$FRONTEND_DIR" && exec npm run dev -- --host 127.0.0.1) &
FRONTEND_PID=$!

echo "WKBN local environment is running. Press Ctrl+C to stop both servers."
wait "$BACKEND_PID" "$FRONTEND_PID"
