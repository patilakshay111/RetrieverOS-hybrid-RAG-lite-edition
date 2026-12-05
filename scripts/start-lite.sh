#!/usr/bin/env bash
# Start RetrieverOS Lite (API + Web) on macOS/Linux.
# Usage: bash scripts/start-lite.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

API_PORT=8000
WEB_PORT=5173

if [ ! -f .env ]; then
  echo "No .env found. Copying from .env.lite.example (or .env.example)..."
  if [ -f .env.lite.example ]; then cp .env.lite.example .env;
  elif [ -f .env.example ]; then cp .env.example .env; fi
  echo "Created .env — edit it to add your provider key, then re-run."
fi

echo "Starting API on http://localhost:${API_PORT} ..."
PYTHONPATH=src python -m uvicorn rag_pipeline.api:app --host 127.0.0.1 --port "$API_PORT" --reload &
API_PID=$!

echo "Starting Web on http://localhost:${WEB_PORT} ..."
VITE_AUTH_MODE=none VITE_API_BASE_URL= npm --prefix web run dev -- --host 127.0.0.1 --port "$WEB_PORT" &
WEB_PID=$!

echo ""
echo "Done. Open http://localhost:${WEB_PORT} (API docs: http://localhost:${API_PORT}/docs)"
echo "API PID $API_PID, Web PID $WEB_PID"
echo "To stop: kill $API_PID $WEB_PID  (or run bash scripts/stop-lite.sh)"
wait
