"""Optional SMTP alerts for high-risk semantic states.

Config priority:
1) ENV/.env (recommended for cloud)
2) JSON file at EMAIL_NOTIFY_CONFIG_PATH
"""
import json
import smtplib
import ssl
import threading
import time
from email.mime.text import MIMEText
from email.utils import formataddr
from pathlib import Path
from typing import Any, Dict, Optional

from app.config import (
    EMAIL_NOTIFY_ALERT_EVENT_LABELS,
    EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY,
    EMAIL_NOTIFY_ALERT_RISK_LEVELS,
    EMAIL_NOTIFY_CONFIG_PATH,
    EMAIL_NOTIFY_COOLDOWN_SECONDS,
    EMAIL_NOTIFY_ENABLED,
    EMAIL_NOTIFY_FROM_NAME,
    EMAIL_NOTIFY_FROM_ADDRESS,
    EMAIL_NOTIFY_SMTP_HOST,
    EMAIL_NOTIFY_SMTP_PASSWORD,
    EMAIL_NOTIFY_SMTP_PORT,
    EMAIL_NOTIFY_SSL_INSECURE,
    EMAIL_NOTIFY_SMTP_USERNAME,
    EMAIL_NOTIFY_SUBJECT_PREFIX,
    EMAIL_NOTIFY_TO_ADDRESSES,
    EMAIL_NOTIFY_USE_SSL,
    EMAIL_NOTIFY_USE_TLS,
)

_last_send_at: float = 0.0
_lock = threading.Lock()


def _load_settings() -> Optional[Dict[str, Any]]:
    settings: Dict[str, Any] = {}

    path = Path(EMAIL_NOTIFY_CONFIG_PATH)
    if path.is_file():
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                settings.update(data)
        except (json.JSONDecodeError, OSError):
            pass

    # ENV overrides for cloud/demo deployment.
    if EMAIL_NOTIFY_SMTP_HOST:
        to_addrs = [x.strip() for x in EMAIL_NOTIFY_TO_ADDRESSES.split(",") if x.strip()]
        settings.update(
            {
                "enabled": EMAIL_NOTIFY_ENABLED,
                "smtp_host": EMAIL_NOTIFY_SMTP_HOST,
                "smtp_port": EMAIL_NOTIFY_SMTP_PORT,
                "use_tls": EMAIL_NOTIFY_USE_TLS,
                "use_ssl": EMAIL_NOTIFY_USE_SSL,
                "smtp_username": EMAIL_NOTIFY_SMTP_USERNAME,
                "smtp_password": EMAIL_NOTIFY_SMTP_PASSWORD,
                "from_name": EMAIL_NOTIFY_FROM_NAME,
                "from_address": EMAIL_NOTIFY_FROM_ADDRESS,
                "to_addresses": to_addrs,
                "subject_prefix": EMAIL_NOTIFY_SUBJECT_PREFIX,
                "cooldown_seconds": EMAIL_NOTIFY_COOLDOWN_SECONDS,
                "ssl_insecure": EMAIL_NOTIFY_SSL_INSECURE,
                "alert_on_risk_levels": [x.strip() for x in EMAIL_NOTIFY_ALERT_RISK_LEVELS.split(",") if x.strip()],
                "alert_on_event_labels": [x.strip() for x in EMAIL_NOTIFY_ALERT_EVENT_LABELS.split(",") if x.strip()],
                "alert_on_physical_emergency": EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY,
            }
        )

    if not isinstance(settings, dict) or not settings:
        return None
    return settings


def _should_fire(settings: Dict[str, Any], snapshot: Dict[str, Any]) -> bool:
    if not settings.get("enabled"):
        return False
    risk = str(snapshot.get("risk_level", "low"))
    event = str(snapshot.get("event_label", "none"))
    physical = str(snapshot.get("physical_state", ""))
    levels = list(settings.get("alert_on_risk_levels") or ["high"])
    events = list(
        settings.get("alert_on_event_labels")
        or [
            "fall_detected",
            "post_fall_monitoring",
            "spo2_warning",
            "temperature_warning",
        ]
    )
    if risk in levels:
        return True
    if event in events:
        return True
    if physical == "emergency" and settings.get("alert_on_physical_emergency", True):
        return True
    return False


def _send_sync(settings: Dict[str, Any], snapshot: Dict[str, Any]) -> None:
    host = str(settings["smtp_host"])
    port = int(settings.get("smtp_port", 587))
    use_tls = bool(settings.get("use_tls", True))
    use_ssl = bool(settings.get("use_ssl", False))
    username = str(settings.get("smtp_username", "") or "")
    password = str(settings.get("smtp_password", "") or "")
    from_addr = str(settings["from_address"])
    from_name = str(settings.get("from_name", "") or "")
    to_list = settings["to_addresses"]
    if isinstance(to_list, str):
        to_list = [to_list]
    to_addrs = [str(x) for x in to_list]

    prefix = str(settings.get("subject_prefix", "[Elderly Companion]"))
    subject = "{0} Health alert: {1}".format(prefix, snapshot.get("event_label", "notice"))

    body_lines = [
        "Automated notice from the elderly companion prototype.",
        "",
        "state_summary: {0}".format(snapshot.get("state_summary")),
        "activity: {0}".format(snapshot.get("activity")),
        "physical_state: {0}".format(snapshot.get("physical_state")),
        "risk_level: {0}".format(snapshot.get("risk_level")),
        "confidence: {0}".format(snapshot.get("confidence")),
        "",
        "Full JSON snapshot is attached below for debugging.",
        "",
        json.dumps(snapshot, ensure_ascii=False, indent=2, default=str),
    ]
    body = "\n".join(body_lines)

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name, from_addr)) if from_name else from_addr
    msg["To"] = ", ".join(to_addrs)

    context = ssl.create_default_context()
    if bool(settings.get("ssl_insecure", False)):
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=30) as server:
            if username:
                server.login(username, password)
            server.sendmail(from_addr, to_addrs, msg.as_string())
        return

    with smtplib.SMTP(host, port, timeout=30) as server:
        server.ehlo()
        if use_tls:
            server.starttls(context=context)
            server.ehlo()
        if username:
            server.login(username, password)
        server.sendmail(from_addr, to_addrs, msg.as_string())


def maybe_send_health_alert_email(snapshot: Dict[str, Any]) -> None:
    settings = _load_settings()
    if not settings or not _should_fire(settings, snapshot):
        return

    cooldown = float(settings.get("cooldown_seconds", 300))
    global _last_send_at

    with _lock:
        now = time.time()
        if now - _last_send_at < cooldown:
            return
        _last_send_at = now

    def runner() -> None:
        try:
            _send_sync(settings, snapshot)
        except Exception as exc:
            print("[email_notify] send failed: {0}".format(exc))

    threading.Thread(target=runner, daemon=True).start()
