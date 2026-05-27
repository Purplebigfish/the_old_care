#!/usr/bin/env python3
import argparse
import importlib
import os
import select
import shlex
import socket
import socketserver
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import launch_openbayes_config as config


EXCLUDED_DIR_NAMES = {".git", ".venv", "__pycache__", "logs"}
EXCLUDED_FILE_NAMES = {".DS_Store"}


def parse_args():
    parser = argparse.ArgumentParser(
        description="Connect to OpenBayes, ensure the remote environment is ready, start services, and open a local SSH tunnel.",
    )
    parser.add_argument(
        "--skip-sync",
        action="store_true",
        help="Skip syncing local project files before remote checks and startup.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Run remote checks and service startup, but do not keep a local tunnel open.",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the browser automatically after the tunnel is ready.",
    )
    return parser.parse_args()


def ensure_paramiko():
    try:
        return importlib.import_module("paramiko")
    except ImportError:
        print("`paramiko` was not found locally. Installing it for the current user...")
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--user",
                "paramiko",
                "-i",
                config.PYPI_INDEX_URL,
            ]
        )
        importlib.invalidate_caches()
        return importlib.import_module("paramiko")


def shell_quote(value):
    return shlex.quote(str(value))


def should_exclude(relative_path):
    if any(part in EXCLUDED_DIR_NAMES for part in relative_path.parts):
        return True
    if relative_path.name in EXCLUDED_FILE_NAMES:
        return True
    if relative_path.name.startswith("._"):
        return True
    if relative_path.suffix == ".pyc":
        return True
    if relative_path.parts and relative_path.parts[0] == "data" and relative_path.suffix == ".db":
        return True
    return False


def create_project_archive():
    temp_dir = tempfile.mkdtemp(prefix="openbayes-launcher-")
    archive_path = Path(temp_dir) / "elderly-companion.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        for path in PROJECT_ROOT.rglob("*"):
            relative_path = path.relative_to(PROJECT_ROOT)
            if should_exclude(relative_path):
                continue
            archive.add(path, arcname=str(relative_path))
    return archive_path


def print_connection_summary():
    print("Remote connection settings:")
    print("  host     =", config.SERVER_HOST)
    print("  port     =", config.SERVER_PORT)
    print("  user     =", config.SERVER_USER)
    env_password = os.getenv("OPENBAYES_SERVER_PASSWORD")
    config_password = getattr(config, "SERVER_PASSWORD", None)
    effective_password = env_password if env_password is not None else config_password
    password_label = "(empty)" if not effective_password else "(set)"
    print("  password =", password_label, "(use env OPENBAYES_SERVER_PASSWORD to override)")
    key_file = os.getenv("OPENBAYES_SERVER_KEY_FILE") or getattr(config, "SERVER_KEY_FILE", None)
    if key_file:
        print("  key_file =", key_file, "(use env OPENBAYES_SERVER_KEY_FILE to override)")
    print("Remote service settings:")
    print("  project  =", config.REMOTE_PROJECT_ROOT)
    print("  model    =", config.REMOTE_MODEL_DIR)
    print("  vLLM     =", "http://127.0.0.1:{0}".format(config.REMOTE_VLLM_PORT))
    print("  FastAPI  =", "http://127.0.0.1:{0}".format(config.REMOTE_HTTP_PORT))
    print("Tunnel settings:")
    print("  local    = http://{0}:{1}".format(config.LOCAL_FORWARD_HOST, config.LOCAL_FORWARD_PORT))
    print("  remote   = http://{0}:{1}".format(config.REMOTE_HTTP_HOST, config.REMOTE_HTTP_PORT))
    print("(All tunables: scripts/cloud/launch_openbayes_config.py)")
    print()


def _ssh_timeouts():
    return (
        int(getattr(config, "SSH_CONNECT_TIMEOUT_SECONDS", 30)),
        int(getattr(config, "SSH_BANNER_TIMEOUT_SECONDS", 30)),
        int(getattr(config, "SSH_AUTH_TIMEOUT_SECONDS", 30)),
    )


def _resolve_ssh_credentials():
    host = os.getenv("OPENBAYES_SERVER_HOST") or config.SERVER_HOST
    port = int(os.getenv("OPENBAYES_SERVER_PORT") or config.SERVER_PORT)
    user = os.getenv("OPENBAYES_SERVER_USER") or config.SERVER_USER
    password = os.getenv("OPENBAYES_SERVER_PASSWORD")
    if password is None:
        password = getattr(config, "SERVER_PASSWORD", None)
    if password == "":
        password = None
    key_file = os.getenv("OPENBAYES_SERVER_KEY_FILE") or getattr(config, "SERVER_KEY_FILE", None)
    if key_file == "":
        key_file = None
    otp = os.getenv("OPENBAYES_SERVER_OTP")
    if otp == "":
        otp = None
    return host, port, user, password, key_file, otp


def _connect_ssh_keyboard_interactive(paramiko_module, host, port, user, password, otp):
    connect_timeout, banner_timeout, auth_timeout = _ssh_timeouts()
    sock = socket.create_connection((host, port), timeout=connect_timeout)
    transport = paramiko_module.Transport(sock)
    transport.banner_timeout = banner_timeout
    transport.auth_timeout = auth_timeout
    transport.start_client(timeout=connect_timeout)

    def handler(title, instructions, prompts):
        responses = []
        for prompt_text, _show_input in prompts:
            lower = (prompt_text or "").lower()
            if any(token in lower for token in ("verification", "otp", "code", "token")):
                if not otp:
                    raise RuntimeError(
                        "SSH server requested an OTP/verification code. "
                        "Set env OPENBAYES_SERVER_OTP and retry."
                    )
                responses.append(otp)
            else:
                responses.append(password or "")
        return responses

    transport.auth_interactive(username=user, handler=handler)
    client = paramiko_module.SSHClient()
    client.set_missing_host_key_policy(paramiko_module.AutoAddPolicy())
    client._transport = transport
    return client


def connect_ssh(paramiko_module):
    host, port, user, password, key_file, otp = _resolve_ssh_credentials()
    connect_timeout, banner_timeout, auth_timeout = _ssh_timeouts()

    client = paramiko_module.SSHClient()
    client.set_missing_host_key_policy(paramiko_module.AutoAddPolicy())
    try:
        client.connect(
            hostname=host,
            port=port,
            username=user,
            password=password,
            key_filename=key_file,
            timeout=connect_timeout,
            banner_timeout=banner_timeout,
            auth_timeout=auth_timeout,
            allow_agent=False,
            look_for_keys=False,
        )
        return client
    except Exception as exc:
        ssh_exception = getattr(paramiko_module, "ssh_exception", None)
        auth_exc = getattr(ssh_exception, "AuthenticationException", ()) if ssh_exception else ()
        bad_type_exc = getattr(ssh_exception, "BadAuthenticationType", ()) if ssh_exception else ()

        is_auth_error = isinstance(exc, auth_exc) or isinstance(exc, bad_type_exc)
        if is_auth_error and password:
            try:
                return _connect_ssh_keyboard_interactive(
                    paramiko_module, host=host, port=port, user=user, password=password, otp=otp
                )
            except Exception:
                pass

        allowed_types = None
        if ssh_exception:
            try:
                sock = socket.create_connection((host, port), timeout=connect_timeout)
                transport = paramiko_module.Transport(sock)
                transport.banner_timeout = banner_timeout
                transport.auth_timeout = auth_timeout
                transport.start_client(timeout=connect_timeout)
                try:
                    transport.auth_none(user)
                except bad_type_exc as e:
                    allowed_types = getattr(e, "allowed_types", None)
                finally:
                    transport.close()
            except Exception:
                allowed_types = None

        hint_lines = [
            "SSH authentication failed.",
            "- Verify the account/password by running:",
            "    ssh -p {port} {user}@{host}".format(port=port, user=user, host=host),
            "- If the server requires OTP/verification code, set env OPENBAYES_SERVER_OTP.",
            "- If the server requires a private key, set env OPENBAYES_SERVER_KEY_FILE.",
        ]
        if allowed_types:
            hint_lines.append("- Server allowed auth methods: {0}".format(", ".join(allowed_types)))
        raise RuntimeError("\n".join(hint_lines)) from exc


def run_remote_command(client, command, timeout=None, stream_output=True):
    stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    channel = stdout.channel
    stdout_chunks = []
    stderr_chunks = []
    started_at = time.time()
    last_heartbeat = started_at
    heartbeat_seconds = 20

    # Stream remote output to avoid long silent waits (for example model downloads).
    while True:
        had_output = False
        if channel.recv_ready():
            chunk = channel.recv(4096).decode("utf-8", errors="replace")
            if chunk:
                stdout_chunks.append(chunk)
                had_output = True
                if stream_output:
                    print(chunk, end="", flush=True)
        if channel.recv_stderr_ready():
            chunk = channel.recv_stderr(4096).decode("utf-8", errors="replace")
            if chunk:
                stderr_chunks.append(chunk)
                had_output = True
                if stream_output:
                    print(chunk, end="", file=sys.stderr, flush=True)

        if channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready():
            break

        now = time.time()
        if stream_output and not had_output and now - last_heartbeat >= heartbeat_seconds:
            print("[remote] Still running... ({0}s elapsed)".format(int(now - started_at)))
            last_heartbeat = now
        if had_output:
            last_heartbeat = now
        time.sleep(0.2)

    exit_status = channel.recv_exit_status()
    stdout_text = "".join(stdout_chunks)
    stderr_text = "".join(stderr_chunks)

    if exit_status != 0:
        raise RuntimeError(
            "Remote command failed with exit code {0}.\n{1}".format(
                exit_status,
                stderr_text or stdout_text,
            )
        )
    return stdout_text, stderr_text


def sync_project(client):
    print("[1/4] Syncing local project to persistent remote workspace...")
    remote_cache_dir = getattr(config, "REMOTE_DEPLOY_CACHE_DIR", "{0}/.deploy-cache".format(config.OPENBAYES_HOME))
    remote_archive = "{0}/elderly-companion.tar.gz".format(remote_cache_dir)
    run_remote_command(
        client,
        "mkdir -p {cache_dir} {project_dir}".format(
            cache_dir=shell_quote(remote_cache_dir),
            project_dir=shell_quote(config.REMOTE_PROJECT_ROOT),
        ),
        stream_output=False,
    )

    archive_path = create_project_archive()
    try:
        with client.open_sftp() as sftp:
            sftp.put(str(archive_path), remote_archive)
        run_remote_command(
            client,
            "tar -xzf {archive} -C {project_dir}".format(
                archive=shell_quote(remote_archive),
                project_dir=shell_quote(config.REMOTE_PROJECT_ROOT),
            ),
            timeout=int(getattr(config, "SYNC_EXTRACT_TIMEOUT_SECONDS", 120)),
            stream_output=False,
        )
    finally:
        archive_path.unlink(missing_ok=True)
        archive_path.parent.rmdir()


def start_remote_environment(client):
    print("[2/4] Checking persistent remote environment and starting services...")
    llm_name_override = getattr(config, "REMOTE_APP_LLM_MODEL_NAME", None)
    remote_command = """
set -e
export OPENBAYES_HOME={openbayes_home}
export PROJECT_ROOT={project_root}
export MODEL_ROOT={model_root}
export MODEL_DIR={model_dir}
export MODEL_NAME={model_name}
export SERVED_MODEL_NAME={served_model_name}
export PYPI_INDEX_URL={pypi_index}
export PYPI_INDEX_URL_CANDIDATES={pypi_index_candidates}
export MODEL_DOWNLOAD_PROVIDER={model_download_provider}
export HF_ENDPOINT_CANDIDATES={hf_endpoint_candidates}
export HF_DOWNLOAD_MAX_WORKERS={hf_download_max_workers}
export CACHE_ROOT={cache_root}
export VLLM_PORT={vllm_port}
export FASTAPI_PORT={fastapi_port}
export VLLM_DTYPE={vllm_dtype}
export VLLM_MAX_MODEL_LEN={vllm_max_len}
export VLLM_ENFORCE_EAGER={vllm_enforce_eager}
export OPENAI_COMPATIBLE_BASE_URL={openai_base}
export REMOTE_APP_LLM_PROVIDER={remote_app_llm_provider}
export REMOTE_APP_LLM_MODEL_NAME={remote_app_llm_model_name}
export REMOTE_APP_OPENAI_API_KEY={remote_app_openai_key}
export REMOTE_APP_OPENAI_TIMEOUT_SECONDS={remote_app_openai_timeout}
export REMOTE_APP_EMAIL_NOTIFY_ENABLED={remote_app_email_notify_enabled}
export REMOTE_APP_EMAIL_NOTIFY_SMTP_HOST={remote_app_email_notify_smtp_host}
export REMOTE_APP_EMAIL_NOTIFY_SMTP_PORT={remote_app_email_notify_smtp_port}
export REMOTE_APP_EMAIL_NOTIFY_SMTP_USERNAME={remote_app_email_notify_smtp_username}
export REMOTE_APP_EMAIL_NOTIFY_SMTP_PASSWORD={remote_app_email_notify_smtp_password}
export REMOTE_APP_EMAIL_NOTIFY_FROM_NAME={remote_app_email_notify_from_name}
export REMOTE_APP_EMAIL_NOTIFY_FROM_ADDRESS={remote_app_email_notify_from_address}
export REMOTE_APP_EMAIL_NOTIFY_TO_ADDRESSES={remote_app_email_notify_to_addresses}
export REMOTE_APP_EMAIL_NOTIFY_SUBJECT_PREFIX={remote_app_email_notify_subject_prefix}
export REMOTE_APP_EMAIL_NOTIFY_USE_TLS={remote_app_email_notify_use_tls}
export REMOTE_APP_EMAIL_NOTIFY_USE_SSL={remote_app_email_notify_use_ssl}
export REMOTE_APP_EMAIL_NOTIFY_SSL_INSECURE={remote_app_email_notify_ssl_insecure}
export REMOTE_APP_EMAIL_NOTIFY_COOLDOWN_SECONDS={remote_app_email_notify_cooldown_seconds}
export REMOTE_APP_EMAIL_NOTIFY_ALERT_RISK_LEVELS={remote_app_email_notify_alert_risk_levels}
export REMOTE_APP_EMAIL_NOTIFY_ALERT_EVENT_LABELS={remote_app_email_notify_alert_event_labels}
export REMOTE_APP_EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY={remote_app_email_notify_alert_physical_emergency}
if [ ! -f "$PROJECT_ROOT/scripts/cloud/remote_bootstrap_openbayes.sh" ]; then
    echo "[remote] Project scripts not found at $PROJECT_ROOT." >&2
    echo "[remote] This usually means the project has not been synced to the persistent volume yet (or OPENBAYES_HOME changed)." >&2
    echo "[remote] Fix: re-run the launcher WITHOUT --skip-sync to upload the project, or set REMOTE_PROJECT_ROOT correctly." >&2
    exit 127
fi

model_ready() {{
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
}}

if [ -x "$PROJECT_ROOT/.venv/bin/python" ] && model_ready; then
  bash "$PROJECT_ROOT/scripts/cloud/stop_openbayes_services.sh" || true
  bash "$PROJECT_ROOT/scripts/cloud/start_openbayes_services.sh"
else
  bash "$PROJECT_ROOT/scripts/cloud/remote_bootstrap_openbayes.sh"
fi
""".format(
        openbayes_home=shell_quote(config.OPENBAYES_HOME),
        project_root=shell_quote(config.REMOTE_PROJECT_ROOT),
        model_root=shell_quote(config.REMOTE_MODEL_ROOT),
        model_dir=shell_quote(config.REMOTE_MODEL_DIR),
        model_name=shell_quote(config.MODEL_NAME),
        served_model_name=shell_quote(config.SERVED_MODEL_NAME),
        pypi_index=shell_quote(config.PYPI_INDEX_URL),
        pypi_index_candidates=shell_quote(
            getattr(
                config,
                "PYPI_INDEX_URL_CANDIDATES",
                "https://pypi.org/simple https://pypi.tuna.tsinghua.edu.cn/simple",
            )
        ),
        model_download_provider=shell_quote(getattr(config, "MODEL_DOWNLOAD_PROVIDER", "smart")),
        hf_endpoint_candidates=shell_quote(
            getattr(config, "HF_ENDPOINT_CANDIDATES", "https://hf-mirror.com https://huggingface.co")
        ),
        hf_download_max_workers=shell_quote(getattr(config, "HF_DOWNLOAD_MAX_WORKERS", 8)),
        cache_root=shell_quote(getattr(config, "REMOTE_CACHE_ROOT", config.OPENBAYES_HOME + "/cache")),
        vllm_port=shell_quote(getattr(config, "REMOTE_VLLM_PORT", 8001)),
        fastapi_port=shell_quote(getattr(config, "REMOTE_HTTP_PORT", 8000)),
        vllm_dtype=shell_quote(getattr(config, "REMOTE_VLLM_DTYPE", "half")),
        vllm_max_len=shell_quote(getattr(config, "REMOTE_VLLM_MAX_MODEL_LEN", 4096)),
        vllm_enforce_eager=shell_quote("1" if getattr(config, "REMOTE_VLLM_ENFORCE_EAGER", True) else "0"),
        openai_base=shell_quote(config.remote_openai_compatible_base_url()),
        remote_app_llm_provider=shell_quote(getattr(config, "REMOTE_APP_LLM_PROVIDER", "openai_compatible")),
        remote_app_llm_model_name=shell_quote(
            llm_name_override if llm_name_override is not None else ""
        ),
        remote_app_openai_key=shell_quote(getattr(config, "REMOTE_APP_OPENAI_API_KEY", "EMPTY")),
        remote_app_openai_timeout=shell_quote(getattr(config, "REMOTE_APP_OPENAI_TIMEOUT_SECONDS", 180)),
        remote_app_email_notify_enabled=shell_quote(
            "1" if getattr(config, "REMOTE_APP_EMAIL_NOTIFY_ENABLED", False) else "0"
        ),
        remote_app_email_notify_smtp_host=shell_quote(getattr(config, "REMOTE_APP_EMAIL_NOTIFY_SMTP_HOST", "")),
        remote_app_email_notify_smtp_port=shell_quote(getattr(config, "REMOTE_APP_EMAIL_NOTIFY_SMTP_PORT", 587)),
        remote_app_email_notify_smtp_username=shell_quote(
            getattr(config, "REMOTE_APP_EMAIL_NOTIFY_SMTP_USERNAME", "")
        ),
        remote_app_email_notify_smtp_password=shell_quote(
            getattr(config, "REMOTE_APP_EMAIL_NOTIFY_SMTP_PASSWORD", "")
        ),
        remote_app_email_notify_from_name=shell_quote(
            getattr(config, "REMOTE_APP_EMAIL_NOTIFY_FROM_NAME", "")
        ),
        remote_app_email_notify_from_address=shell_quote(
            getattr(config, "REMOTE_APP_EMAIL_NOTIFY_FROM_ADDRESS", "")
        ),
        remote_app_email_notify_to_addresses=shell_quote(
            getattr(config, "REMOTE_APP_EMAIL_NOTIFY_TO_ADDRESSES", "")
        ),
        remote_app_email_notify_subject_prefix=shell_quote(
            getattr(config, "REMOTE_APP_EMAIL_NOTIFY_SUBJECT_PREFIX", "[Elderly Companion]")
        ),
        remote_app_email_notify_use_tls=shell_quote(
            "1" if getattr(config, "REMOTE_APP_EMAIL_NOTIFY_USE_TLS", True) else "0"
        ),
        remote_app_email_notify_use_ssl=shell_quote(
            "1" if getattr(config, "REMOTE_APP_EMAIL_NOTIFY_USE_SSL", False) else "0"
        ),
        remote_app_email_notify_ssl_insecure=shell_quote(
            "1" if getattr(config, "REMOTE_APP_EMAIL_NOTIFY_SSL_INSECURE", False) else "0"
        ),
        remote_app_email_notify_cooldown_seconds=shell_quote(
            getattr(config, "REMOTE_APP_EMAIL_NOTIFY_COOLDOWN_SECONDS", 300)
        ),
        remote_app_email_notify_alert_risk_levels=shell_quote(
            getattr(config, "REMOTE_APP_EMAIL_NOTIFY_ALERT_RISK_LEVELS", "high")
        ),
        remote_app_email_notify_alert_event_labels=shell_quote(
            getattr(
                config,
                "REMOTE_APP_EMAIL_NOTIFY_ALERT_EVENT_LABELS",
                "fall_detected,post_fall_monitoring,spo2_warning,temperature_warning",
            )
        ),
        remote_app_email_notify_alert_physical_emergency=shell_quote(
            "1" if getattr(config, "REMOTE_APP_EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY", True) else "0"
        ),
    )
    run_remote_command(
        client,
        "bash -lc {0}".format(shell_quote(remote_command)),
        timeout=int(getattr(config, "REMOTE_BOOTSTRAP_TIMEOUT_SECONDS", 3600)),
    )


def verify_remote_health(client):
    print("[3/4] Verifying remote services...")
    vllm_port = int(getattr(config, "REMOTE_VLLM_PORT", 8001))
    app_port = int(getattr(config, "REMOTE_HTTP_PORT", 8000))
    health_command = """
python3 - <<'PY'
import urllib.request
for url in (
    "http://127.0.0.1:{vllm}/v1/models",
    "http://127.0.0.1:{app}/api/llm/health",
):
    with urllib.request.urlopen(url, timeout=20) as response:
        print(url)
        print(response.read().decode("utf-8"))
PY
""".format(
        vllm=vllm_port,
        app=app_port,
    )
    run_remote_command(
        client,
        "bash -lc {0}".format(shell_quote(health_command)),
        timeout=int(getattr(config, "REMOTE_HEALTH_CHECK_TIMEOUT_SECONDS", 120)),
    )


def make_handler_class(transport):
    class TunnelHandler(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                channel = transport.open_channel(
                    kind="direct-tcpip",
                    dest_addr=(config.REMOTE_HTTP_HOST, config.REMOTE_HTTP_PORT),
                    src_addr=self.request.getpeername(),
                )
            except Exception as exc:
                print("Failed to open tunnel channel:", exc, file=sys.stderr)
                return

            if channel is None:
                print("SSH transport returned no channel.", file=sys.stderr)
                return

            try:
                while True:
                    readable, _, _ = select.select([self.request, channel], [], [])
                    if self.request in readable:
                        data = self.request.recv(1024)
                        if not data:
                            break
                        channel.sendall(data)
                    if channel in readable:
                        data = channel.recv(1024)
                        if not data:
                            break
                        self.request.sendall(data)
            finally:
                channel.close()
                self.request.close()

    return TunnelHandler


def start_local_tunnel(client, open_browser):
    print("[4/4] Opening local tunnel...")
    transport = client.get_transport()
    if transport is None or not transport.is_active():
        raise RuntimeError("SSH transport is not active.")

    handler_class = make_handler_class(transport)

    class ReusableTCPServer(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = ReusableTCPServer((config.LOCAL_FORWARD_HOST, config.LOCAL_FORWARD_PORT), handler_class)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    target_url = "http://{0}:{1}".format(config.LOCAL_FORWARD_HOST, config.LOCAL_FORWARD_PORT)
    print()
    print("Tunnel is ready:")
    print("  {0}".format(target_url))
    print("  {0}/companion".format(target_url))
    print("  {0}/simulator-visualization".format(target_url))
    print("Press Ctrl+C to close the tunnel.")

    if open_browser:
        webbrowser.open(target_url)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nClosing tunnel...")
    finally:
        server.shutdown()
        server.server_close()


def main():
    args = parse_args()
    print_connection_summary()

    paramiko_module = ensure_paramiko()
    client = connect_ssh(paramiko_module)
    try:
        if config.SYNC_PROJECT_BEFORE_START and not args.skip_sync:
            sync_project(client)
        else:
            print("[1/4] Project sync skipped.")

        start_remote_environment(client)
        verify_remote_health(client)

        if args.check_only:
            print("[4/4] Remote environment is ready. Tunnel was skipped because --check-only was used.")
            return

        start_local_tunnel(client, open_browser=(config.AUTO_OPEN_BROWSER and not args.no_browser))
    finally:
        client.close()


if __name__ == "__main__":
    main()
