#!/usr/bin/env python3
"""
Test email sending script (verifies whether the SMTP configuration works).

Usage examples:
  .venv/bin/python scripts/test_email_notify.py
  .venv/bin/python scripts/test_email_notify.py --event-label fall_detected --risk-level high
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from app.email_notify import _load_settings, _send_sync  # noqa: E402


def build_test_snapshot(event_label: str, risk_level: str, activity: str, physical_state: str) -> dict:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "device_id": "email_test_device",
        "activity": activity,
        "event_label": event_label,
        "physical_state": physical_state,
        "risk_level": risk_level,
        "confidence": 0.99,
        "prompt_trigger": True,
        "state_summary": "test email path for SMTP connectivity",
        "reason_codes": ["manual_test"],
        "features": {
            "heart_rate_current": 112,
            "spo2_current": 96,
            "motion_mean": 0.95,
        },
    }


def _load_settings_from_openbayes_config() -> Optional[Dict[str, Any]]:
    cfg = Path(__file__).resolve().parent / "cloud" / "launch_openbayes_config.py"
    if not cfg.is_file():
        return None
    spec = importlib.util.spec_from_file_location("launch_openbayes_config_email_test", str(cfg))
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    smtp_host = str(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_SMTP_HOST", "") or "").strip()
    if not smtp_host:
        return None
    to_raw = str(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_TO_ADDRESSES", "") or "")
    to_addrs = [x.strip() for x in to_raw.split(",") if x.strip()]
    return {
        "enabled": bool(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_ENABLED", False)),
        "smtp_host": smtp_host,
        "smtp_port": int(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_SMTP_PORT", 587)),
        "use_tls": bool(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_USE_TLS", True)),
        "use_ssl": bool(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_USE_SSL", False)),
        "smtp_username": str(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_SMTP_USERNAME", "") or ""),
        "smtp_password": str(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_SMTP_PASSWORD", "") or ""),
        "from_name": str(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_FROM_NAME", "") or ""),
        "from_address": str(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_FROM_ADDRESS", "") or ""),
        "to_addresses": to_addrs,
        "subject_prefix": str(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_SUBJECT_PREFIX", "[Elderly Companion]") or ""),
        "ssl_insecure": bool(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_SSL_INSECURE", False)),
        "cooldown_seconds": int(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_COOLDOWN_SECONDS", 300)),
        "alert_on_risk_levels": [
            x.strip()
            for x in str(getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_ALERT_RISK_LEVELS", "high") or "").split(",")
            if x.strip()
        ],
        "alert_on_event_labels": [
            x.strip()
            for x in str(
                getattr(
                    mod,
                    "REMOTE_APP_EMAIL_NOTIFY_ALERT_EVENT_LABELS",
                    "fall_detected,post_fall_monitoring,spo2_warning,temperature_warning",
                )
                or ""
            ).split(",")
            if x.strip()
        ],
        "alert_on_physical_emergency": bool(
            getattr(mod, "REMOTE_APP_EMAIL_NOTIFY_ALERT_PHYSICAL_EMERGENCY", True)
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Test SMTP email notification sending")
    parser.add_argument("--event-label", default="fall_detected")
    parser.add_argument("--risk-level", default="high")
    parser.add_argument("--activity", default="post_fall_monitoring")
    parser.add_argument("--physical-state", default="emergency")
    args = parser.parse_args()

    settings = _load_settings()
    source = ".env/EMAIL_NOTIFY_CONFIG_PATH"
    if not settings:
        settings = _load_settings_from_openbayes_config()
        source = "scripts/cloud/launch_openbayes_config.py"
    if not settings:
        print("FAIL: email settings not found (check .env / EMAIL_NOTIFY_CONFIG_PATH / launch_openbayes_config.py)")
        return 1

    print("Loaded email settings (source: {0}, sensitive values hidden):".format(source))
    print(
        json.dumps(
            {
                "enabled": bool(settings.get("enabled")),
                "smtp_host": settings.get("smtp_host"),
                "smtp_port": settings.get("smtp_port"),
                "use_tls": settings.get("use_tls"),
                "use_ssl": settings.get("use_ssl"),
                "smtp_username": settings.get("smtp_username"),
                "from_name": settings.get("from_name"),
                "from_address": settings.get("from_address"),
                "to_addresses": settings.get("to_addresses"),
                "subject_prefix": settings.get("subject_prefix"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    snapshot = build_test_snapshot(
        event_label=args.event_label,
        risk_level=args.risk_level,
        activity=args.activity,
        physical_state=args.physical_state,
    )
    print("\nAbout to send a test email; test snapshot:")
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))

    try:
        _send_sync(settings, snapshot)
        print("\nOK: test email sent successfully.")
        return 0
    except Exception as exc:
        print("\nFAIL: test email failed to send: {0}".format(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

