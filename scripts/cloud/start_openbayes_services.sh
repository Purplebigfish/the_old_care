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
MODEL_DIR="${MODEL_DIR:-$OPENBAYES_HOME/models/Qwen2.5-7B-Instruct}"
VENV_DIR="${VENV_DIR:-$PROJECT_ROOT/.venv}"
LOG_DIR="${LOG_DIR:-$PROJECT_ROOT/logs}"
SERVED_MODEL_NAME="${SERVED_MODEL_NAME:-Qwen2.5-7B-Instruct}"
VLLM_PORT="${VLLM_PORT:-8001}"
FASTAPI_PORT="${FASTAPI_PORT:-8000}"
VLLM_DTYPE="${VLLM_DTYPE:-half}"
VLLM_MAX_MODEL_LEN="${VLLM_MAX_MODEL_LEN:-4096}"
VLLM_ENFORCE_EAGER="${VLLM_ENFORCE_EAGER:-1}"
VLLM_USE_FLASHINFER_SAMPLER="${VLLM_USE_FLASHINFER_SAMPLER:-0}"
REMOTE_APP_LLM_PROVIDER="${REMOTE_APP_LLM_PROVIDER:-openai_compatible}"
REMOTE_APP_LLM_MODEL_NAME="${REMOTE_APP_LLM_MODEL_NAME:-}"
OPENAI_COMPATIBLE_BASE_URL="${OPENAI_COMPATIBLE_BASE_URL:-http://127.0.0.1:${VLLM_PORT}/v1}"
REMOTE_APP_OPENAI_API_KEY="${REMOTE_APP_OPENAI_API_KEY:-EMPTY}"
REMOTE_APP_OPENAI_TIMEOUT_SECONDS="${REMOTE_APP_OPENAI_TIMEOUT_SECONDS:-180}"
REMOTE_APP_EMAIL_NOTIFY_ENABLED="${REMOTE_APP_EMAIL_NOTIFY_ENABLED:-0}"
REMOTE_APP_EMAIL_NOTIFY_SMTP_HOST="${REMOTE_APP_EMAIL_NOTIFY_SMTP_HOST:-}"
REMOTE_APP_EMAIL_NOTIFY_SMTP_PORT="${REMOTE_APP_EMAIL_NOTIFY_SMTP_PORT:-587}"
REMOTE_APP_EMAIL_NOTIFY_SMTP_USERNAME="${REMOTE_APP_EMAIL_NOTIFY_SMTP_USERNAME:-}"
REMOTE_APP_EMAIL_NOTIFY_SMTP_PASSWORD="${REMOTE_APP_EMAIL_NOTIFY_SMTP_PASSWORD:-}"
REMOTE_APP_EMAIL_NOTIFY_FROM_NAME="${REMOTE_APP_EMAIL_NOTIFY_FROM_NAME:-}"
REMOTE_APP_EMAIL_NOTIFY_FROM_ADDRESS="${REMOTE_APP_EMAIL_NOTIFY_FROM_ADDRESS:-}"
REMOTE_APP_EMAIL_NOTIFY_TO_ADDRESSES="${REMOTE_APP_EMAIL_NOTIFY_TO_ADDRESSES:-}"
REMOTE_APP_EMAIL_NOTIFY_SUBJECT_PREFIX="${REMOTE_APP_EMAIL_NOTIFY_SUBJECT_PREFIX:-[Elderly Companion]}"
REMOTE_APP_EMAIL_NOTIFY_USE_TLS="${REMOTE_APP_EMAIL_NOTIFY_USE_TLS:-1}"
REMOTE_APP_EMAIL_NOTIFY_USE_SSL="${REMOTE_APP_EMAIL_NOTIFY_USE_SSL:-0}"
REMOTE_APP_EMAIL_NOTIFY_SSL_INSECURE="${REMOTE_APP_EMAIL_NOTIFY_SSL_INSECURE:-0}"
REMOTE_APP_EMAIL_NOTIFY_COOLDOWN_SECONDS="${REMOTE_APP_EMAIL_NOTIFY_COOLDOWN_SECONDS:-300}"
REMOTE_APP_EMAIL_NOTIFY_ALERT_RISK_LEVELS="${REMOTE_APP_EMAIL_NOTIFY_ALERT_RISK_LEVELS:-high}"
REMOTE_APP_EMAIL_NOTIFY_ALERT_EVENT_LABELS="${REMOTE_APP_EMAIL_NOTIFY_ALERT_EVENT_LABELS:-fall_detected,post_fall_monitoring,spo2_warning,temperature_warning}"
REMOTE_APP_EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY="${REMOTE_APP_EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY:-1}"
LLM_MODEL_EFFECTIVE="${REMOTE_APP_LLM_MODEL_NAME:-$SERVED_MODEL_NAME}"

mkdir -p "$LOG_DIR"
source "$VENV_DIR/bin/activate"

set +e
FLASHINFER_DISTS="$(
python - <<'PY' 2>/dev/null
import sys

try:
  import flashinfer  # noqa: F401
except Exception:
  sys.exit(1)

try:
  from importlib.metadata import packages_distributions
except Exception:
  packages_distributions = None

dists = []
if packages_distributions is not None:
  dists = packages_distributions().get("flashinfer", []) or []

print(" ".join(dict.fromkeys(dists)))
PY
)"
FLASHINFER_RC="$?"
set -e

if [ "$FLASHINFER_RC" = "0" ] && [ -n "$FLASHINFER_DISTS" ]; then
  echo "[start] Detected flashinfer; uninstalling distributions: $FLASHINFER_DISTS"
  pip uninstall -y $FLASHINFER_DISTS >/dev/null 2>&1 || true
fi
pip uninstall -y flashinfer >/dev/null 2>&1 || true

EAGER_PART=""
if [ "$VLLM_ENFORCE_EAGER" = "1" ]; then
  EAGER_PART="--enforce-eager"
fi

export VLLM_PORT FASTAPI_PORT
export VLLM_USE_FLASHINFER_SAMPLER
export LOG_DIR

cat > "$PROJECT_ROOT/.env" <<ENVEOF
LLM_PROVIDER=${REMOTE_APP_LLM_PROVIDER}
LLM_MODEL_NAME=${LLM_MODEL_EFFECTIVE}
OPENAI_COMPATIBLE_BASE_URL=${OPENAI_COMPATIBLE_BASE_URL}
OPENAI_COMPATIBLE_API_KEY=${REMOTE_APP_OPENAI_API_KEY}
OPENAI_COMPATIBLE_TIMEOUT_SECONDS=${REMOTE_APP_OPENAI_TIMEOUT_SECONDS}
EMAIL_NOTIFY_ENABLED=${REMOTE_APP_EMAIL_NOTIFY_ENABLED}
EMAIL_NOTIFY_SMTP_HOST=${REMOTE_APP_EMAIL_NOTIFY_SMTP_HOST}
EMAIL_NOTIFY_SMTP_PORT=${REMOTE_APP_EMAIL_NOTIFY_SMTP_PORT}
EMAIL_NOTIFY_SMTP_USERNAME=${REMOTE_APP_EMAIL_NOTIFY_SMTP_USERNAME}
EMAIL_NOTIFY_SMTP_PASSWORD=${REMOTE_APP_EMAIL_NOTIFY_SMTP_PASSWORD}
EMAIL_NOTIFY_FROM_NAME=${REMOTE_APP_EMAIL_NOTIFY_FROM_NAME}
EMAIL_NOTIFY_FROM_ADDRESS=${REMOTE_APP_EMAIL_NOTIFY_FROM_ADDRESS}
EMAIL_NOTIFY_TO_ADDRESSES=${REMOTE_APP_EMAIL_NOTIFY_TO_ADDRESSES}
EMAIL_NOTIFY_SUBJECT_PREFIX=${REMOTE_APP_EMAIL_NOTIFY_SUBJECT_PREFIX}
EMAIL_NOTIFY_USE_TLS=${REMOTE_APP_EMAIL_NOTIFY_USE_TLS}
EMAIL_NOTIFY_USE_SSL=${REMOTE_APP_EMAIL_NOTIFY_USE_SSL}
EMAIL_NOTIFY_SSL_INSECURE=${REMOTE_APP_EMAIL_NOTIFY_SSL_INSECURE}
EMAIL_NOTIFY_COOLDOWN_SECONDS=${REMOTE_APP_EMAIL_NOTIFY_COOLDOWN_SECONDS}
EMAIL_NOTIFY_ALERT_RISK_LEVELS=${REMOTE_APP_EMAIL_NOTIFY_ALERT_RISK_LEVELS}
EMAIL_NOTIFY_ALERT_EVENT_LABELS=${REMOTE_APP_EMAIL_NOTIFY_ALERT_EVENT_LABELS}
EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY=${REMOTE_APP_EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY}
ENVEOF

nohup bash -lc "cd '$PROJECT_ROOT' && source '$VENV_DIR/bin/activate' && exec vllm serve '$MODEL_DIR' --host 0.0.0.0 --port ${VLLM_PORT} --served-model-name '$SERVED_MODEL_NAME' --dtype ${VLLM_DTYPE} --max-model-len ${VLLM_MAX_MODEL_LEN} --attention-backend FLASH_ATTN ${EAGER_PART}" \
  > "$LOG_DIR/vllm.log" 2>&1 &
printf '%s\n' "$!" > "$LOG_DIR/vllm.pid"

echo "[start] vLLM starting (pid=$(cat "$LOG_DIR/vllm.pid"))..."
echo "[start] vLLM log: $LOG_DIR/vllm.log"

python - <<'PY'
import os
import sys
import time
import urllib.request
from collections import deque


def tail(path: str, n: int = 25) -> str:
  try:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
      return "".join(deque(f, maxlen=n))
  except Exception:
    return ""


deadline = time.time() + 600
port = os.environ.get("VLLM_PORT", "8001")
url = "http://127.0.0.1:{0}/v1/models".format(port)
log_dir = os.environ.get("LOG_DIR") or ""
log_path = os.path.join(log_dir, "vllm.log") if log_dir else ""

last_report = 0.0
start = time.time()

while time.time() < deadline:
  try:
    with urllib.request.urlopen(url, timeout=5) as response:
      if response.status == 200:
        sys.exit(0)
  except Exception:
    now = time.time()
    if now - last_report >= 20:
      elapsed = int(now - start)
      print("[start] Waiting for vLLM... ({0}s elapsed)".format(elapsed), flush=True)
      if log_path:
        text = tail(log_path, n=200)
        if text.strip():
          print("[start] vLLM log tail:\n" + text, flush=True)
      last_report = now
    time.sleep(5)

raise SystemExit("Timed out waiting for vLLM at {0}".format(url))
PY

nohup bash -lc "cd '$PROJECT_ROOT' && source '$VENV_DIR/bin/activate' && exec uvicorn app.main:app --host 0.0.0.0 --port ${FASTAPI_PORT} --env-file '$PROJECT_ROOT/.env'" \
  > "$LOG_DIR/app.log" 2>&1 &
printf '%s\n' "$!" > "$LOG_DIR/app.pid"

echo "[start] FastAPI starting (pid=$(cat "$LOG_DIR/app.pid"))..."
echo "[start] FastAPI log: $LOG_DIR/app.log"

python - <<'PY'
import os
import sys
import time
import urllib.request
from collections import deque


def tail(path: str, n: int = 25) -> str:
  try:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
      return "".join(deque(f, maxlen=n))
  except Exception:
    return ""


deadline = time.time() + 120
port = os.environ.get("FASTAPI_PORT", "8000")
url = "http://127.0.0.1:{0}/api/llm/health".format(port)
log_dir = os.environ.get("LOG_DIR") or ""
log_path = os.path.join(log_dir, "app.log") if log_dir else ""

last_report = 0.0
start = time.time()

while time.time() < deadline:
  try:
    with urllib.request.urlopen(url, timeout=5) as response:
      if response.status == 200:
        sys.exit(0)
  except Exception:
    now = time.time()
    if now - last_report >= 10:
      elapsed = int(now - start)
      print("[start] Waiting for FastAPI... ({0}s elapsed)".format(elapsed), flush=True)
      if log_path:
        text = tail(log_path, n=200)
        if text.strip():
          print("[start] FastAPI log tail:\n" + text, flush=True)
      last_report = now
    time.sleep(2)

raise SystemExit("Timed out waiting for FastAPI at {0}".format(url))
PY
