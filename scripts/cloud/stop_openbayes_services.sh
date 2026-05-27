#!/usr/bin/env bash
set -euo pipefail

if [ -z "${OPENBAYES_HOME:-}" ]; then
  if [ -d "/hyperai/home" ]; then
    OPENBAYES_HOME="/hyperai/home"
  else
    OPENBAYES_HOME="/openbayes/home"
  fi
fi
PROJECT_ROOT="${PROJECT_ROOT:-$OPENBAYES_HOME/elderly-companion}"
LOG_DIR="${LOG_DIR:-$PROJECT_ROOT/logs}"
MODEL_DIR="${MODEL_DIR:-$OPENBAYES_HOME/models/BioMistral-7B}"
FASTAPI_PORT="${FASTAPI_PORT:-8000}"

for name in vllm app; do
  pid_file="$LOG_DIR/${name}.pid"
  if [ -s "$pid_file" ]; then
    pid="$(cat "$pid_file")"
    if [ -n "$pid" ]; then
      kill "$pid" || true
    fi
    rm -f "$pid_file"
  fi
done

pkill -f "vllm serve $MODEL_DIR" || true
pkill -f "uvicorn app.main:app --host 0.0.0.0 --port $FASTAPI_PORT" || true
