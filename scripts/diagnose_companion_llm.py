#!/usr/bin/env python3
"""
Companion / LLM pipeline self-check: config → upstream health → semantic snapshot → trial generation
(optionally send a chat message).

Usage (when the app is running):
  python scripts/diagnose_companion_llm.py
  python scripts/diagnose_companion_llm.py --base-url http://127.0.0.1:8000
    python scripts/diagnose_companion_llm.py --base-url https://your-domain --insecure --test-chat
  python scripts/diagnose_companion_llm.py --from-openbayes-config
  python scripts/diagnose_companion_llm.py --base-url https://host --http-port 443

If HTTPS is self-signed / has an incomplete cert chain (CERTIFICATE_VERIFY_FAILED), add --insecure,
or: export DIAGNOSE_SSL_INSECURE=1

Test local Ollama only (no FastAPI dependency):
  python scripts/diagnose_companion_llm.py --direct-ollama-only [--insecure]

Environment variables follow app.config: LLM_PROVIDER, OLLAMA_BASE_URL, LLM_MODEL_NAME, etc.
App under diagnosis: DIAGNOSE_APP_BASE_URL (may include a path, e.g. https://host/myapp)
If you still get 404, set a sub-path prefix: --root-path /prefix or DIAGNOSE_APP_ROOT_PATH.
HTTP port: --http-port or DIAGNOSE_APP_HTTP_PORT (appended when base-url has no port; OpenBayes uses SERVER_PORT for SSH and LOCAL_FORWARD_PORT for Web).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import ssl
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib import error, request
from urllib.parse import urlsplit, urlunsplit

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)


def build_insecure_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def http_json(
    method: str,
    url: str,
    body: Optional[Dict[str, Any]] = None,
    timeout: int = 120,
    ssl_context: Optional[ssl.SSLContext] = None,
) -> Tuple[int, Any]:
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = request.Request(url, data=data, headers=headers, method=method.upper())
    open_kw: Dict[str, Any] = {"timeout": timeout}
    if ssl_context is not None:
        open_kw["context"] = ssl_context
    try:
        with request.urlopen(req, **open_kw) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw.strip() else {}
    except error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        preview = err_body[:1200].strip()
        try:
            payload = json.loads(err_body) if err_body.strip() else {"detail": preview}
        except (json.JSONDecodeError, ValueError):
            payload = {
                "detail": "response is not JSON (often HTML from nginx/cdn)",
                "body_preview": preview or "(empty)",
            }
        return exc.code, payload
    except error.URLError as exc:
        err = str(exc.reason)
        hint = ""
        if "CERTIFICATE_VERIFY_FAILED" in err or "certificate verify failed" in err.lower():
            hint = " (add --insecure or DIAGNOSE_SSL_INSECURE=1 to skip certificate verification; diagnostics only)"
        return -1, {"error": err + hint}


def print_section(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def resolve_app_base(base_url: str, root_path: str) -> str:
    """Build the external app base URL (no trailing slash)."""
    b = base_url.strip().rstrip("/")
    r = (root_path or "").strip().strip("/")
    if r:
        return "{0}/{1}".format(b, r)
    return b


def load_openbayes_http_base_from_config() -> str:
    """Read the local tunnel HTTP base URL from scripts/cloud/launch_openbayes_config.py."""
    cfg = Path(__file__).resolve().parent / "cloud" / "launch_openbayes_config.py"
    if not cfg.is_file():
        raise SystemExit("Config file not found: {0}".format(cfg))
    spec = importlib.util.spec_from_file_location("launch_openbayes_config_diag", str(cfg))
    if spec is None or spec.loader is None:
        raise SystemExit("Unable to load: {0}".format(cfg))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    host = getattr(mod, "LOCAL_FORWARD_HOST", "127.0.0.1")
    local_port = int(getattr(mod, "LOCAL_FORWARD_PORT", 18000))
    url = "http://{0}:{1}".format(host, local_port)
    print(
        "launch_openbayes_config: SERVER_PORT={0} (SSH) REMOTE_HTTP_PORT={1} (remote FastAPI)\n"
        "Local browser/diagnostics should use tunnel: {2}\n".format(
            getattr(mod, "SERVER_PORT", "?"),
            getattr(mod, "REMOTE_HTTP_PORT", "?"),
            url,
        )
    )
    return url


def apply_optional_http_port(base_url: str, port: Optional[int]) -> str:
    """If URL has no port, append :port (useful when https://host is not on default 443)."""
    if port is None:
        return base_url.strip()
    s = base_url.strip()
    parts = urlsplit(s)
    if parts.port is not None:
        return s
    host = parts.hostname
    if not host:
        return s
    netloc = host + ":{0}".format(int(port))
    if parts.username:
        auth = parts.username
        if parts.password:
            auth += ":{0}".format(parts.password)
        netloc = auth + "@" + netloc
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def api_url(app_base: str, path: str) -> str:
    p = path if path.startswith("/") else "/{0}".format(path)
    return "{0}{1}".format(app_base.rstrip("/"), p)


def run_direct_ollama(ssl_context: Optional[ssl.SSLContext]) -> int:
    from app.config import LLM_MODEL_NAME, OLLAMA_BASE_URL, OLLAMA_TIMEOUT_SECONDS

    base = OLLAMA_BASE_URL.rstrip("/")
    print_section("[A] Direct Ollama: list models GET /api/tags")
    code, data = http_json("GET", "{0}/api/tags".format(base), timeout=15, ssl_context=ssl_context)
    if code != 200:
        print("FAIL cannot access {0}/api/tags, HTTP/network: {1}".format(base, code))
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 1
    names = [m.get("name", "") for m in data.get("models", [])]
    print("OK available models: {0}".format(names))
    if LLM_MODEL_NAME not in names and not any(LLM_MODEL_NAME in n for n in names):
        print(
            "WARN configured LLM_MODEL_NAME={0} has no exact match; check the tag name (including :latest)".format(
                LLM_MODEL_NAME
            )
        )

    print_section("[B] Direct Ollama: minimal generate (JSON)")
    gen_body = {
        "model": LLM_MODEL_NAME,
        "prompt": 'Reply with exactly this JSON: {"reply_text":"pong","tone":"gentle","intent":"check_in","urgency":"low","should_speak":true}',
        "stream": False,
        "format": "json",
        "options": {"num_predict": 128, "temperature": 0.1},
    }
    code, raw = http_json(
        "POST",
        "{0}/api/generate".format(base),
        body=gen_body,
        timeout=OLLAMA_TIMEOUT_SECONDS,
        ssl_context=ssl_context,
    )
    if code != 200:
        print("FAIL POST /api/generate")
        print(json.dumps(raw, ensure_ascii=False, indent=2))
        return 1
    resp_text = (raw.get("response") or "").strip()
    print("OK raw response (first 400 chars):")
    print(resp_text[:400])
    try:
        obj = json.loads(resp_text)
        if "reply_text" not in obj:
            print("WARN JSON has no reply_text; the app may take a fallback path")
        else:
            print("OK JSON contains reply_text")
    except json.JSONDecodeError:
        print("WARN response is not valid JSON; the app will fall back to plain text")
    return 0


def run_via_app(
    base_url: str,
    root_path: str,
    test_chat: bool,
    ssl_context: Optional[ssl.SSLContext],
) -> int:
    base = resolve_app_base(base_url, root_path)
    exit_code = 0
    print("App base URL: {0}".format(base))

    url1 = api_url(base, "/api/llm/protocol")
    print_section("[1] App protocol GET /api/llm/protocol")
    print("Request: GET {0}".format(url1))
    code, data = http_json("GET", url1, timeout=30, ssl_context=ssl_context)
    if code != 200:
        print("FAIL HTTP {0}".format(code))
        print(json.dumps(data, ensure_ascii=False, indent=2))
        if code == 404:
            print(
                "\nHint: 404 means there is no FastAPI route at this URL. Please verify:\n"
                "  · In the companion page URL that opens in your browser, is there an extra path segment after the domain? (put it in --base-url or --root-path)\n"
                "  · Whether the platform maps the service to a different port/subdomain\n"
                "  · Try opening: {0}/docs and check whether it is this project's Swagger UI\n".format(base)
            )
        return 1
    print("OK provider={0} model={1}".format(data.get("provider"), data.get("model_name")))
    print("   ollama_base_url={0}".format(data.get("ollama_base_url")))
    print("   openai_compatible_base_url={0}".format(data.get("openai_compatible_base_url")))

    print_section("[2] Upstream health GET /api/llm/health")
    code, data = http_json("GET", api_url(base, "/api/llm/health"), timeout=60, ssl_context=ssl_context)
    if code != 200:
        print("FAIL HTTP {0}".format(code))
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 1
    health = data.get("health") or {}
    ok = health.get("ok")
    present = health.get("configured_model_present")
    available_models = health.get("available_models") or []
    print("health.ok={0} configured_model_present={1}".format(ok, present))
    if available_models:
        print("available_models={0}".format(available_models))
    if not ok:
        print("FAIL upstream self-check failed: {0}".format(health.get("error_message")))
        exit_code = 1
    elif not present:
        print("WARN configured model name is not present upstream; ensure it matches vLLM served-model-name")
        print("Hint: if you just changed launch_openbayes_config.py, rerun the cloud launch script to refresh the remote .env")
        exit_code = 1 if exit_code == 0 else exit_code
    else:
        print("OK")

    print_section("[3] Semantic snapshot GET /api/semantic/latest")
    code, data = http_json("GET", api_url(base, "/api/semantic/latest"), timeout=30, ssl_context=ssl_context)
    if code != 200:
        print("FAIL HTTP {0}".format(code))
        return 1
    snap = data.get("semantic_latest")
    if not snap:
        print("FAIL semantic_latest is empty. Inject data via the simulator first, then test chat/generate.")
        return 1
    print(
        "OK snapshot present activity={0} physical_state={1} risk={2}".format(
        snap.get("activity"), snap.get("physical_state"), snap.get("risk_level"),
    ))

    print_section("[4] Trial generate POST /api/llm/generate (same path used by companion/simulator)")
    code, data = http_json("POST", api_url(base, "/api/llm/generate"), timeout=180, ssl_context=ssl_context)
    if code != 200:
        print("FAIL HTTP {0}".format(code))
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 1
    status = data.get("status")
    adapter = data.get("adapter_response") or {}
    parsed = adapter.get("parsed_reply")
    err = adapter.get("error_message")
    success = adapter.get("success")
    raw_head = (adapter.get("raw_text") or "")[:320]
    print("status={0} adapter.success={1}".format(status, success))
    if err:
        print("error_message: {0}".format(err))
        low_err = str(err).lower()
        if "does not exist" in low_err and "model" in low_err:
            print(
                "Diagnosis: the app's LLM_MODEL_NAME does not exist upstream (commonly after switching models without restarting cloud services, or name mismatch)."
            )
            if available_models:
                print("Suggestion: use one of the upstream available models: {0}".format(available_models))
    if parsed:
        print("OK parsed_reply.reply_text (first 200 chars): {0}".format((parsed.get("reply_text") or "")[:200]))
    else:
        print("FAIL missing parsed_reply; raw output (first 320 chars):\n{0}".format(raw_head))
        exit_code = 1

    if test_chat:
        print_section("[5] Chat POST /api/companion/message (writes to DB; diagnostics only)")
        code, cdata = http_json(
            "POST",
            api_url(base, "/api/companion/message"),
            body={"content": "ping diagnostics"},
            timeout=180,
            ssl_context=ssl_context,
        )
        if code != 200:
            print("FAIL HTTP {0}".format(code))
            print(json.dumps(cdata, ensure_ascii=False, indent=2))
            return 1
        msgs = cdata.get("messages") or []
        last = msgs[-1] if msgs else {}
        print(
            "Last message role={0} content (first 200 chars): {1}".format(
            last.get("role"),
            (last.get("content") or "")[:200],
        )
        extra = cdata.get("adapter_response")
        if extra and not extra.get("parsed_reply") and extra.get("error_message"):
            print("adapter_response.error_message: {0}".format(extra.get("error_message")))
            exit_code = 1

    return exit_code


def main() -> None:
    parser = argparse.ArgumentParser(description="Diagnose companion LLM pipeline")
    parser.add_argument(
        "--base-url",
        default=None,
        help="External app base URL; defaults to DIAGNOSE_APP_BASE_URL or http://127.0.0.1:8000",
    )
    parser.add_argument(
        "--from-openbayes-config",
        action="store_true",
        help="Use LOCAL_FORWARD_HOST:LOCAL_FORWARD_PORT from scripts/cloud/launch_openbayes_config.py (SSH tunnel to Web)",
    )
    parser.add_argument(
        "--http-port",
        type=int,
        default=None,
        help="If base-url has no port, force-append this port; or set DIAGNOSE_APP_HTTP_PORT",
    )
    parser.add_argument(
        "--root-path",
        default=os.getenv("DIAGNOSE_APP_ROOT_PATH", ""),
        help="If APIs are served under a sub-path, set it (no leading/trailing /), e.g. myapp",
    )
    parser.add_argument(
        "--direct-ollama-only",
        action="store_true",
        help="Do not call the app; directly call Ollama using app.config",
    )
    parser.add_argument(
        "--test-chat",
        action="store_true",
        help="Additionally POST /api/companion/message to test the chat path",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable HTTPS cert verification (for self-signed/incomplete chain; diagnostics only)",
    )
    args = parser.parse_args()
    insecure = bool(args.insecure) or os.getenv("DIAGNOSE_SSL_INSECURE", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    ssl_ctx = build_insecure_ssl_context() if insecure else None
    if insecure:
        print("Note: --insecure enabled; TLS certificate verification is disabled (recommended for diagnostics only).\n")

    if args.direct_ollama_only:
        rc = run_direct_ollama(ssl_ctx)
    else:
        if args.from_openbayes_config:
            base_url = load_openbayes_http_base_from_config()
        elif args.base_url:
            base_url = args.base_url
        else:
            base_url = os.getenv("DIAGNOSE_APP_BASE_URL", "http://127.0.0.1:8000")
        http_port = args.http_port
        if http_port is None and os.getenv("DIAGNOSE_APP_HTTP_PORT", "").strip():
            try:
                http_port = int(os.getenv("DIAGNOSE_APP_HTTP_PORT", "").strip())
            except ValueError:
                http_port = None
        base_url = apply_optional_http_port(base_url, http_port)
        rc = run_via_app(base_url, args.root_path, args.test_chat, ssl_ctx)
    sys.exit(rc)


if __name__ == "__main__":
    main()
