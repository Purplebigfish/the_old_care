#!/usr/bin/env python3
"""Stop OpenBayes remote services and release local tunnel / optional local HTTP port."""
import argparse
import importlib
import os
import platform
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import launch_openbayes_config as config


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Stop vLLM and FastAPI on the remote OpenBayes host, and optionally "
            "terminate the local process(es) listening on the tunnel port."
        ),
    )
    parser.add_argument(
        "--remote-only",
        action="store_true",
        help="Only run the remote stop script over SSH; do not touch local listeners.",
    )
    parser.add_argument(
        "--local-only",
        action="store_true",
        help="Only free local ports (tunnel); do not connect to the server.",
    )
    parser.add_argument(
        "--kill-local-http",
        action="store_true",
        help=(
            "Also terminate any process listening on the local machine at "
            "REMOTE_HTTP_PORT (from config, usually 8000). Use only if you "
            "run the FastAPI app locally and want it stopped."
        ),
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
    import socket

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
                import socket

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
    exit_status = stdout.channel.recv_exit_status()
    stdout_text = stdout.read().decode("utf-8", errors="replace")
    stderr_text = stderr.read().decode("utf-8", errors="replace")

    if stream_output and stdout_text.strip():
        print(stdout_text.rstrip())
    if stream_output and stderr_text.strip():
        print(stderr_text.rstrip(), file=sys.stderr)

    if exit_status != 0:
        raise RuntimeError(
            "Remote command failed with exit code {0}: {1}\n{2}".format(
                exit_status,
                command,
                stderr_text or stdout_text,
            )
        )
    return stdout_text, stderr_text


def remote_stop_services():
    paramiko_module = ensure_paramiko()
    print("[remote] Connecting to {0}:{1}...".format(config.SERVER_HOST, config.SERVER_PORT))
    client = connect_ssh(paramiko_module)
    try:
        remote_inner = """set -euo pipefail
export OPENBAYES_HOME={openbayes_home}
export PROJECT_ROOT={project_root}
export MODEL_DIR={model_dir}
export FASTAPI_PORT={fastapi_port}
bash "$PROJECT_ROOT/scripts/cloud/stop_openbayes_services.sh"
""".format(
            openbayes_home=shlex.quote(config.OPENBAYES_HOME),
            project_root=shlex.quote(config.REMOTE_PROJECT_ROOT),
            model_dir=shlex.quote(config.REMOTE_MODEL_DIR),
            fastapi_port=shlex.quote(str(getattr(config, "REMOTE_HTTP_PORT", 8000))),
        )
        print("[remote] Running stop_openbayes_services.sh ...")
        run_remote_command(
            client,
            "bash -lc {0}".format(shlex.quote(remote_inner)),
            timeout=int(getattr(config, "REMOTE_STOP_COMMAND_TIMEOUT_SECONDS", 120)),
        )
        print("[remote] Done.")
    finally:
        client.close()


def _pids_listening_tcp_port(port):
    """Return a set of PIDs that have a TCP LISTEN socket on `port` (localhost or all)."""
    pids = set()
    system = platform.system()
    if system in ("Darwin", "Linux"):
        try:
            out = subprocess.check_output(
                ["lsof", "-nP", "-iTCP:{0}".format(port), "-sTCP:LISTEN", "-t"],
                stderr=subprocess.DEVNULL,
                text=True,
            )
            for line in out.strip().splitlines():
                line = line.strip()
                if line.isdigit():
                    pids.add(int(line))
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass
    elif system == "Windows":
        try:
            out = subprocess.check_output(
                ["netstat", "-ano", "-p", "TCP"],
                text=True,
                errors="replace",
            )
            suffix = ":{0}".format(port)
            for line in out.splitlines():
                if "LISTENING" not in line:
                    continue
                parts = line.split()
                if len(parts) < 5:
                    continue
                local_ep = parts[1]
                if not local_ep.endswith(suffix):
                    continue
                try:
                    pid = int(parts[-1])
                except ValueError:
                    continue
                if pid > 0:
                    pids.add(pid)
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass
    return pids


def _kill_pids_unix(pids, force=False):
    for pid in sorted(pids):
        try:
            os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
        except ProcessLookupError:
            pass


def _kill_pids_windows(pids):
    for pid in sorted(pids):
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F", "/T"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )


def free_local_port(port, label):
    pids = _pids_listening_tcp_port(port)
    if not pids:
        print("[local] No process listening on {0} ({1}).".format(port, label))
        return
    print(
        "[local] Stopping listener(s) on port {0} ({1}): PID(s) {2}".format(
            port,
            label,
            ", ".join(str(p) for p in sorted(pids)),
        )
    )
    if platform.system() == "Windows":
        _kill_pids_windows(pids)
    else:
        _kill_pids_unix(pids, force=False)
        time.sleep(1.5)
        remaining = _pids_listening_tcp_port(port) & pids
        if remaining:
            print("[local] Force killing remaining PID(s): {0}".format(", ".join(map(str, sorted(remaining)))))
            _kill_pids_unix(remaining, force=True)
    print("[local] Port {0} cleared.".format(port))


def local_stop_tunnel_and_optional_http(kill_local_http):
    free_local_port(config.LOCAL_FORWARD_PORT, "tunnel / launch_openbayes")
    if kill_local_http:
        free_local_port(config.REMOTE_HTTP_PORT, "local FastAPI (optional)")


def main():
    args = parse_args()
    if args.remote_only and args.local_only:
        print("Cannot use --remote-only and --local-only together.", file=sys.stderr)
        sys.exit(2)

    try:
        if not args.local_only:
            remote_stop_services()
        if not args.remote_only:
            local_stop_tunnel_and_optional_http(args.kill_local_http)
    except Exception as exc:
        print("Error: {0}".format(exc), file=sys.stderr)
        sys.exit(1)

    print("All requested shutdown steps finished.")


if __name__ == "__main__":
    main()
