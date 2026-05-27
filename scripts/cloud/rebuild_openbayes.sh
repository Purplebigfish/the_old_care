#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "[0/4] Writing ssh_command from scripts/cloud/launch_openbayes_config.py"
python3 "$SCRIPT_DIR/sync_ssh_command_from_config.py"

SSH_FILE="${SSH_FILE:-$PROJECT_ROOT/ssh_command}"
REMOTE_PROJECT_ROOT="$(python3 -c "import sys; sys.path.insert(0, r'''${SCRIPT_DIR}'''); import launch_openbayes_config as c; print(c.REMOTE_PROJECT_ROOT)")"
REMOTE_HOME="$(python3 -c "import sys; sys.path.insert(0, r'''${SCRIPT_DIR}'''); import launch_openbayes_config as c; print(getattr(c, 'OPENBAYES_HOME', '/openbayes/home'))")"
PYPI_INDEX_URL_CANDIDATES="$(python3 -c "import sys; sys.path.insert(0, r'''${SCRIPT_DIR}'''); import launch_openbayes_config as c; print(getattr(c, 'PYPI_INDEX_URL_CANDIDATES', 'https://pypi.org/simple https://pypi.tuna.tsinghua.edu.cn/simple'))")"
HF_ENDPOINT_CANDIDATES="$(python3 -c "import sys; sys.path.insert(0, r'''${SCRIPT_DIR}'''); import launch_openbayes_config as c; print(getattr(c, 'HF_ENDPOINT_CANDIDATES', 'https://hf-mirror.com https://huggingface.co'))")"

if ! command -v sshpass >/dev/null 2>&1; then
  echo "sshpass is required but not installed." >&2
  exit 1
fi

if [ ! -f "$SSH_FILE" ]; then
  echo "Missing ssh command file: $SSH_FILE" >&2
  exit 1
fi

SSH_COMMAND_LINE="$(awk 'NF {print; exit}' "$SSH_FILE")"
SSH_PASSWORD="$(awk 'NF {count += 1; if (count == 2) {print; exit}}' "$SSH_FILE")"

if [ -z "$SSH_COMMAND_LINE" ] || [ -z "$SSH_PASSWORD" ]; then
  echo "Failed to parse ssh target or password from $SSH_FILE" >&2
  exit 1
fi

REMOTE_TARGET="$(printf '%s\n' "$SSH_COMMAND_LINE" | awk '{print $2}')"
REMOTE_PORT="$(printf '%s\n' "$SSH_COMMAND_LINE" | awk '
  {
    for (i = 1; i <= NF; i += 1) {
      if ($i ~ /^-p/) {
        port = $i
        sub(/^-p/, "", port)
        if (port == "") {
          print $(i + 1)
        } else {
          print port
        }
        exit
      }
    }
  }
')"

if [ -z "$REMOTE_TARGET" ]; then
  echo "Failed to parse remote target from: $SSH_COMMAND_LINE" >&2
  exit 1
fi

if [ -z "$REMOTE_PORT" ]; then
  REMOTE_PORT=22
fi

SSH_BASE=(sshpass -p "$SSH_PASSWORD" ssh -o StrictHostKeyChecking=no -p "$REMOTE_PORT" "$REMOTE_TARGET")

echo "[1/4] Syncing project into persistent workspace: $REMOTE_PROJECT_ROOT"
tar \
  --exclude=".git" \
  --exclude=".venv" \
  --exclude="__pycache__" \
  --exclude=".DS_Store" \
  --exclude="._*" \
  --exclude="data/*.db" \
  -czf - \
  -C "$PROJECT_ROOT" . \
| sshpass -p "$SSH_PASSWORD" ssh -o StrictHostKeyChecking=no -p "$REMOTE_PORT" "$REMOTE_TARGET" \
    "mkdir -p '$REMOTE_PROJECT_ROOT' && tar -xzf - -C '$REMOTE_PROJECT_ROOT'"

echo "[2/4] Cleaning macOS metadata files on remote host"
"${SSH_BASE[@]}" "python3 - <<'PY'
from pathlib import Path
root = Path('$REMOTE_PROJECT_ROOT')
for path in root.rglob('._*'):
    if path.is_file():
        path.unlink()
for path in root.rglob('.DS_Store'):
    if path.is_file():
        path.unlink()
PY"

echo "[3/4] Rebuilding persistent Python environment and model runtime"
"${SSH_BASE[@]}" "export OPENBAYES_HOME='$REMOTE_HOME'; export PYPI_INDEX_URL_CANDIDATES='$PYPI_INDEX_URL_CANDIDATES'; export HF_ENDPOINT_CANDIDATES='$HF_ENDPOINT_CANDIDATES'; bash '$REMOTE_PROJECT_ROOT/scripts/cloud/remote_bootstrap_openbayes.sh'"

echo "[4/4] Done"
echo
echo "Persistent project root: $REMOTE_PROJECT_ROOT"
TUNNEL_PORTS="$(python3 -c "import sys; sys.path.insert(0, r'''${SCRIPT_DIR}'''); import launch_openbayes_config as c; print(c.LOCAL_FORWARD_PORT, c.REMOTE_HTTP_PORT)")"
read -r LOCAL_TUNNEL_PORT REMOTE_APP_PORT <<< "$TUNNEL_PORTS"
echo "Tunnel command (from launch_openbayes_config.py):"
echo "ssh -L ${LOCAL_TUNNEL_PORT}:127.0.0.1:${REMOTE_APP_PORT} ${REMOTE_TARGET} -p${REMOTE_PORT}"
