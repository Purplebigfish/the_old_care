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
MODEL_ROOT="${MODEL_ROOT:-$OPENBAYES_HOME/models}"
MODEL_DIR="${MODEL_DIR:-$MODEL_ROOT/Qwen2.5-7B-Instruct}"
TOOLS_DIR="${TOOLS_DIR:-$OPENBAYES_HOME/cloud-tools}"
VENV_DIR="${VENV_DIR:-$PROJECT_ROOT/.venv}"
CACHE_ROOT="${CACHE_ROOT:-$OPENBAYES_HOME/cache}"
PIP_CACHE_DIR="${PIP_CACHE_DIR:-$CACHE_ROOT/pip}"
MODELSCOPE_CACHE="${MODELSCOPE_CACHE:-$CACHE_ROOT/modelscope}"
HF_HOME="${HF_HOME:-$CACHE_ROOT/huggingface}"
PYPI_INDEX_URL_CANDIDATES="${PYPI_INDEX_URL_CANDIDATES:-https://pypi.org/simple https://pypi.tuna.tsinghua.edu.cn/simple}"
PYPI_INDEX_URL="${PYPI_INDEX_URL:-}"
MODEL_NAME="${MODEL_NAME:-Qwen/Qwen2.5-7B-Instruct}"
SERVED_MODEL_NAME="${SERVED_MODEL_NAME:-Qwen2.5-7B-Instruct}"
MODEL_DOWNLOAD_PROVIDER="${MODEL_DOWNLOAD_PROVIDER:-smart}"
HF_ENDPOINT_CANDIDATES="${HF_ENDPOINT_CANDIDATES:-https://hf-mirror.com https://huggingface.co}"
HF_DOWNLOAD_MAX_WORKERS="${HF_DOWNLOAD_MAX_WORKERS:-8}"
MODEL_REVISION="${MODEL_REVISION:-main}"

echo "[bootstrap] Preparing persistent directories..."

mkdir -p \
  "$PROJECT_ROOT/data" \
  "$PROJECT_ROOT/logs" \
  "$MODEL_ROOT" \
  "$TOOLS_DIR" \
  "$PIP_CACHE_DIR" \
  "$MODELSCOPE_CACHE" \
  "$HF_HOME"

pick_best_pypi_index_url() {
  python - "$PYPI_INDEX_URL_CANDIDATES" <<'PY'
import sys
import time
import urllib.request

candidates = [u.strip() for u in sys.argv[1].split() if u.strip()]
if not candidates:
    print("")
    raise SystemExit(0)

timings = []
for base in candidates:
    base = base.rstrip("/")
    # Probe a real package index page (fast + representative).
    probe_url = base + "/pip/"
    begin = time.time()
    try:
        with urllib.request.urlopen(probe_url, timeout=5):
            timings.append((time.time() - begin, base))
    except Exception:
        pass

if timings:
    timings.sort(key=lambda item: item[0])
    print(timings[0][1])
else:
    print(candidates[0].rstrip("/"))
PY
}

if [ -z "$PYPI_INDEX_URL" ]; then
  PYPI_INDEX_URL="$(pick_best_pypi_index_url)"
fi
if [ -z "$PYPI_INDEX_URL" ]; then
  PYPI_INDEX_URL="https://pypi.org/simple"
fi
echo "[bootstrap] Using PYPI_INDEX_URL: $PYPI_INDEX_URL"

ensure_virtualenv() {
  echo "[bootstrap] Checking virtual environment..."
  if [ -x "$VENV_DIR/bin/python" ]; then
    echo "[bootstrap] Reusing existing virtual environment: $VENV_DIR"
    return
  fi

  echo "[bootstrap] Creating virtual environment with python3 -m venv..."
  if python3 -m venv "$VENV_DIR" >/dev/null 2>&1; then
    echo "[bootstrap] Virtual environment created."
    return
  fi

  echo "[bootstrap] Built-in venv failed; falling back to virtualenv package..."
  python3 -m pip install --upgrade --target "$TOOLS_DIR" pip virtualenv -i "$PYPI_INDEX_URL"
  PYTHONPATH="$TOOLS_DIR${PYTHONPATH:+:$PYTHONPATH}" python3 -m virtualenv "$VENV_DIR"
  echo "[bootstrap] Virtual environment created via virtualenv."
}

ensure_virtualenv

source "$VENV_DIR/bin/activate"
export PIP_CACHE_DIR
export MODELSCOPE_CACHE
export HF_HOME

echo "[bootstrap] Upgrading pip/setuptools/wheel..."
python -m pip install --upgrade pip setuptools wheel --retries 5 --timeout 30 -i "$PYPI_INDEX_URL"
echo "[bootstrap] Installing runtime dependencies (this can take a while)..."
pip install -r "$PROJECT_ROOT/requirements.txt" modelscope huggingface_hub hf_transfer vllm --retries 5 --timeout 30 -i "$PYPI_INDEX_URL"

# Some GPU types / CUDA toolchain combinations can break FlashInfer's JIT arch checks.
# If FlashInfer is installed, vLLM may choose it and then crash during profiling.
echo "[bootstrap] Ensuring FlashInfer is not installed (vLLM will fall back to other backends)..."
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
except Exception:  # pragma: no cover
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
  pip uninstall -y $FLASHINFER_DISTS >/dev/null 2>&1 || true
fi
pip uninstall -y flashinfer >/dev/null 2>&1 || true

model_is_ready() {
  # Consider the model ready if a completion marker exists, or if we can see
  # a config plus at least one large weight shard.
  if [ -f "$MODEL_DIR/.download_complete" ]; then
    return 0
  fi
  if [ ! -f "$MODEL_DIR/config.json" ]; then
    return 1
  fi
  if find "$MODEL_DIR" -maxdepth 1 -type f \( -name '*.safetensors' -o -name '*.bin' \) -size +50M 2>/dev/null | head -n 1 | grep -q .; then
    return 0
  fi
  return 1
}

probe_hf_endpoint_support() {
  # Return 0 if the endpoint can fetch a small file from the model repo via huggingface_hub.
  local endpoint="$1"
  HF_ENDPOINT="$endpoint" HF_HUB_DISABLE_TELEMETRY=1 python - "$MODEL_NAME" "$MODEL_REVISION" <<'PY'
import sys
from huggingface_hub import hf_hub_download

repo_id = sys.argv[1]
revision = sys.argv[2]

# config.json is small and should exist for transformer-style repos.
hf_hub_download(
  repo_id=repo_id,
  filename="config.json",
  revision=revision,
  etag_timeout=8,
)
PY
}

rank_hf_endpoints_for_model() {
  python - "$HF_ENDPOINT_CANDIDATES" "$MODEL_NAME" "$MODEL_REVISION" <<'PY'
import os
import subprocess
import sys
import time

candidates = [u.strip().rstrip("/") for u in sys.argv[1].split() if u.strip()]
repo_id = sys.argv[2].strip()
revision = sys.argv[3].strip() or "main"

results = []
for endpoint in candidates:
  begin = time.time()
  env = dict(os.environ)
  env["HF_ENDPOINT"] = endpoint
  env["HF_HUB_DISABLE_TELEMETRY"] = "1"
  try:
    subprocess.check_call(
      [
        sys.executable,
        "-c",
        "from huggingface_hub import hf_hub_download; hf_hub_download(repo_id=%r, filename='config.json', revision=%r, etag_timeout=8)"
        % (repo_id, revision),
      ],
      env=env,
      stdout=subprocess.DEVNULL,
      stderr=subprocess.DEVNULL,
      timeout=12,
    )
    results.append((time.time() - begin, endpoint))
  except Exception:
    # Mark as unsupported by skipping; fallback list will include official endpoint later.
    pass

results.sort(key=lambda item: item[0])
for _t, endpoint in results:
  print(endpoint)
PY
}

monitor_dir_speed() {
  # Args: <dir> [interval_seconds]
  local target_dir="$1"
  local interval="${2:-20}"
  if [ -z "$target_dir" ]; then
    return 0
  fi

  local last_bytes=0
  local last_ts
  last_ts="$(date +%s)"
  last_bytes="$(du -sb "$target_dir" 2>/dev/null | awk '{print $1}')"
  if [ -z "$last_bytes" ]; then
    last_bytes="$(du -sk "$target_dir" 2>/dev/null | awk '{print $1*1024}')"
  fi
  last_bytes="${last_bytes:-0}"

  while true; do
    sleep "$interval" || break
    local now_ts now_bytes delta_bytes delta_t speed
    now_ts="$(date +%s)"
    now_bytes="$(du -sb "$target_dir" 2>/dev/null | awk '{print $1}')"
    if [ -z "$now_bytes" ]; then
      now_bytes="$(du -sk "$target_dir" 2>/dev/null | awk '{print $1*1024}')"
    fi
    now_bytes="${now_bytes:-0}"
    delta_bytes=$((now_bytes - last_bytes))
    delta_t=$((now_ts - last_ts))
    if [ "$delta_t" -le 0 ]; then
      delta_t=1
    fi
    speed="$(python - "$delta_bytes" "$delta_t" <<'PY'
import sys
delta_bytes=int(sys.argv[1])
delta_t=int(sys.argv[2])
mbps=delta_bytes/float(delta_t)/1024/1024
print(f"{mbps:.2f}")
PY
)"
    echo "[bootstrap] Download speed: ${speed} MB/s (size=$(python - "$now_bytes" <<'PY'
import sys
b=int(sys.argv[1])
print(f"{b/1024/1024/1024:.2f} GB")
PY
))"
    last_bytes="$now_bytes"
    last_ts="$now_ts"
  done
}

pick_download_provider_smart() {
  python - "$HF_ENDPOINT_CANDIDATES" "$MODEL_NAME" "$MODEL_REVISION" <<'PY'
import sys
import time
import urllib.request

def probe(url):
    begin = time.time()
    try:
        with urllib.request.urlopen(url, timeout=5):
            return time.time() - begin
    except Exception:
        return None

hf_candidates = [u.strip().rstrip("/") for u in sys.argv[1].split() if u.strip()]
repo_id = sys.argv[2].strip()
revision = sys.argv[3].strip() or "main"

def hf_config_probe(endpoint):
  # Probe via the same library used for downloads.
  try:
    import os
    import subprocess
    env = dict(os.environ)
    env["HF_ENDPOINT"] = endpoint
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    subprocess.check_call(
      [
        sys.executable,
        "-c",
        "from huggingface_hub import hf_hub_download; hf_hub_download(repo_id=%r, filename='config.json', revision=%r, etag_timeout=8)"
        % (repo_id, revision),
      ],
      env=env,
      stdout=subprocess.DEVNULL,
      stderr=subprocess.DEVNULL,
      timeout=12,
    )
    return True
  except Exception:
    return False

hf_supported = any(hf_config_probe(e) for e in hf_candidates)
modelscope_time = probe("https://www.modelscope.cn/robots.txt")
if hf_supported:
  print("huggingface")
elif modelscope_time is not None:
    print("modelscope")
else:
  # Probing failed for both; keep a deterministic default.
  print("huggingface")
PY
}

download_model_huggingface() {
  local endpoint="$1"
  echo "[bootstrap] Downloading model via HuggingFace endpoint: $endpoint (workers=$HF_DOWNLOAD_MAX_WORKERS)"
  mkdir -p "$MODEL_DIR"
  monitor_dir_speed "$MODEL_DIR" 20 &
  local monitor_pid="$!"
  set +e
  HF_ENDPOINT="$endpoint" HF_HUB_DISABLE_TELEMETRY=1 HF_XET_HIGH_PERFORMANCE=1 python - "$MODEL_NAME" "$MODEL_DIR" "$HF_DOWNLOAD_MAX_WORKERS" "$MODEL_REVISION" <<'PY'
import sys
from huggingface_hub import snapshot_download

model_name = sys.argv[1]
model_dir = sys.argv[2]
max_workers = int(sys.argv[3])
revision = sys.argv[4]
snapshot_download(
    repo_id=model_name,
    local_dir=model_dir,
    local_dir_use_symlinks=False,
    resume_download=True,
    max_workers=max_workers,
    revision=revision,
)
PY
  local rc="$?"
  set -e
  kill "$monitor_pid" >/dev/null 2>&1 || true
  wait "$monitor_pid" >/dev/null 2>&1 || true
  if [ "$rc" -eq 0 ]; then
    touch "$MODEL_DIR/.download_complete" || true
  fi
  return "$rc"
}

download_model() {
  if model_is_ready; then
    echo "[bootstrap] Model already exists. Reusing: $MODEL_DIR"
    touch "$MODEL_DIR/.download_complete" || true
    return
  fi

  if [ -f "$MODEL_DIR/config.json" ]; then
    echo "[bootstrap] Model appears incomplete (config.json exists but weights/marker missing). Resuming download..."
  fi

  echo "[bootstrap] Model not found. Starting download for $MODEL_NAME"
  local provider="$MODEL_DOWNLOAD_PROVIDER"
  if [ "$provider" = "smart" ]; then
    provider="$(pick_download_provider_smart)"
    echo "[bootstrap] Smart provider selection result: $provider"
  fi

  if [ "$provider" = "modelscope" ] || [ "$provider" = "auto" ]; then
    echo "[bootstrap] Trying ModelScope download..."
    if modelscope download --model "$MODEL_NAME" --local_dir "$MODEL_DIR"; then
      echo "[bootstrap] ModelScope download completed."
      touch "$MODEL_DIR/.download_complete" || true
      return
    fi
    echo "[bootstrap] ModelScope download failed."
    if [ "$provider" = "modelscope" ]; then
      return 1
    fi
  fi

  if [ "$provider" = "huggingface" ] || [ "$provider" = "auto" ]; then
    local endpoints ranked
    ranked="$(rank_hf_endpoints_for_model || true)"
    if [ -n "$ranked" ]; then
      endpoints="$ranked"
    else
      # If ranking/probing failed, prefer official endpoint first (best for overseas).
      endpoints="https://huggingface.co
$HF_ENDPOINT_CANDIDATES"
    fi

    echo "[bootstrap] HuggingFace endpoint candidates (ranked):"
    echo "$endpoints" | awk 'NF' | sed 's/^/[bootstrap]   - /'

    # Always include official endpoint as last-resort fallback.
    endpoints="$endpoints
https://huggingface.co"

    while IFS= read -r endpoint; do
      endpoint="${endpoint## }"
      endpoint="${endpoint%% }"
      if [ -z "$endpoint" ]; then
        continue
      fi
      echo "[bootstrap] Trying HuggingFace endpoint: $endpoint"
      if download_model_huggingface "$endpoint"; then
        echo "[bootstrap] HuggingFace download completed."
        return
      fi
      echo "[bootstrap] HuggingFace download failed for endpoint: $endpoint"
    done <<< "$endpoints"

    echo "[bootstrap] All HuggingFace endpoints failed." >&2
    return 1
  fi

  echo "[bootstrap] Unsupported MODEL_DOWNLOAD_PROVIDER: $provider" >&2
  return 1
}

download_model

echo "[bootstrap] Writing runtime .env..."
VLLM_PORT="${VLLM_PORT:-8001}"
REMOTE_APP_LLM_PROVIDER="${REMOTE_APP_LLM_PROVIDER:-openai_compatible}"
REMOTE_APP_LLM_MODEL_NAME="${REMOTE_APP_LLM_MODEL_NAME:-}"
LLM_MODEL_EFFECTIVE="${REMOTE_APP_LLM_MODEL_NAME:-$SERVED_MODEL_NAME}"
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

echo "[bootstrap] Restarting remote services..."
bash "$PROJECT_ROOT/scripts/cloud/stop_openbayes_services.sh" || true
bash "$PROJECT_ROOT/scripts/cloud/start_openbayes_services.sh"
echo "[bootstrap] Bootstrap completed successfully."
