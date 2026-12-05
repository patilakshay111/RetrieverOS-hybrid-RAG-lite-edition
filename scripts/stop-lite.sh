#!/usr/bin/env bash
# Stop RetrieverOS Lite (API on :8000, Web on :5173) on macOS/Linux.
# Usage: bash scripts/stop-lite.sh
set -u
for port in 5173 8000; do
  pids=$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
  if [ -z "$pids" ]; then
    echo "Port $port: nothing listening."
  else
    # shellcheck disable=SC2086
    echo "Stopping PID(s) $pids on port $port ..."
    kill $pids 2>/dev/null || true
    sleep 1
    remaining=$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
    if [ -n "$remaining" ]; then
      echo "Forcing PID(s) $remaining ..."
      # shellcheck disable=SC2086
      kill -9 $remaining 2>/dev/null || true
    fi
    echo "Stopped port $port."
  fi
done
echo "Done."
