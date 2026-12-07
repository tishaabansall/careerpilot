#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "=== CareerPilot AI - Local Laptop Launcher ==="

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "[1/5] Created .env from .env.example"
fi

VENV_PY="$ROOT_DIR/backend/.venv/bin/python"
if [ ! -f "$VENV_PY" ]; then
  echo "[2/5] Creating Python virtual environment..."
  python3 -m venv "$ROOT_DIR/backend/.venv"
  "$VENV_PY" -m pip install --upgrade pip
  "$VENV_PY" -m pip install -r "$ROOT_DIR/backend/requirements.txt"
else
  echo "[2/5] Python venv ready"
fi

echo "[3/5] Running database migrations & checking 5,200-job dataset..."
cd "$ROOT_DIR/backend"
"$VENV_PY" -m alembic upgrade head
JOB_COUNT=$("$VENV_PY" -c "import sqlite3; conn=sqlite3.connect('careerpilot.db'); print(conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0])")
if [ "$JOB_COUNT" -lt 5000 ]; then
  echo "Seeding 5,200 jobs and embeddings..."
  "$VENV_PY" "$ROOT_DIR/scripts/seed_jobs.py"
else
  echo "Database already has $JOB_COUNT jobs"
fi

cd "$ROOT_DIR/frontend"
if [ ! -d "node_modules" ]; then
  echo "[4/5] Installing frontend dependencies..."
  npm install
else
  echo "[4/5] Frontend dependencies ready"
fi

echo "[5/5] Starting Backend (:8000) and Frontend (:5173)..."
cd "$ROOT_DIR/backend"
"$VENV_PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 &
BACK_PID=$!

cd "$ROOT_DIR/frontend"
npm run dev -- --host 127.0.0.1 --port 5173 &
FRONT_PID=$!

trap "kill $BACK_PID $FRONT_PID 2>/dev/null || true" EXIT

echo ""
echo "CareerPilot AI is running!"
echo "  Frontend: http://127.0.0.1:5173"
echo "  Backend:  http://127.0.0.1:8000/docs"
wait
