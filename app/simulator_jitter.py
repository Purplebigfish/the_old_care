"""Small bounded random variation for simulator manual overrides (preset-centered inject)."""
from __future__ import annotations

import random
from typing import Any, Dict


def _clamp_int(value: float, low: int, high: int) -> int:
    return int(max(low, min(high, round(value))))


def _clamp_float(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def apply_scenario_jitter(overrides: Dict[str, Any]) -> Dict[str, Any]:
    """Return a shallow copy of overrides with numeric fields perturbed within clinical-ish bounds."""
    out = dict(overrides)
    if not out:
        return out

    def jitter_int(key: str, span: int, low: int, high: int) -> None:
        v = out.get(key)
        if v is None:
            return
        try:
            base = int(v)
        except (TypeError, ValueError):
            return
        out[key] = _clamp_int(base + random.uniform(-span, span), low, high)

    def jitter_float(key: str, span: float, low: float, high: float) -> None:
        v = out.get(key)
        if v is None:
            return
        try:
            base = float(v)
        except (TypeError, ValueError):
            return
        out[key] = round(_clamp_float(base + random.uniform(-span, span), low, high), 3)

    jitter_int("battery", 2, 0, 100)
    jitter_int("heart_rate", 5, 20, 220)
    jitter_int("spo2", 1, 50, 100)
    jitter_int("blood_pressure_systolic", 5, 70, 220)
    jitter_int("blood_pressure_diastolic", 4, 40, 140)
    # steps / daily_active_minutes are controlled by deterministic stateful logic in app.main
    # to keep daily counters realistic and non-random.
    jitter_int("activity_duration_seconds", max(30, int(0.04 * (out.get("activity_duration_seconds") or 0))), 0, 86400)

    jitter_float("motion_intensity", 0.04, 0.0, 1.0)
    jitter_float("wrist_temperature", 0.2, 20.0, 45.0)

    sdh = out.get("sleep_duration_hours")
    if sdh is not None:
        try:
            base = float(sdh)
        except (TypeError, ValueError):
            pass
        else:
            if base > 0.01:
                out["sleep_duration_hours"] = round(
                    _clamp_float(base + random.uniform(-0.12, 0.12), 0.0, 24.0),
                    2,
                )

    for axis in ("acc_x", "acc_y", "acc_z"):
        v = out.get(axis)
        if v is None:
            continue
        try:
            base = float(v)
        except (TypeError, ValueError):
            continue
        span = max(0.08 * abs(base), 0.05)
        out[axis] = round(base + random.uniform(-span, span), 3)

    for axis in ("gyro_x", "gyro_y", "gyro_z"):
        v = out.get(axis)
        if v is None:
            continue
        try:
            base = float(v)
        except (TypeError, ValueError):
            continue
        span = max(0.12 * abs(base), 0.002)
        out[axis] = round(base + random.uniform(-span, span), 4)

    sys_v = out.get("blood_pressure_systolic")
    dia_v = out.get("blood_pressure_diastolic")
    if sys_v is not None and dia_v is not None:
        try:
            sys_i = int(sys_v)
            dia_i = int(dia_v)
        except (TypeError, ValueError):
            pass
        else:
            if dia_i >= sys_i - 15:
                out["blood_pressure_diastolic"] = max(40, sys_i - 20)

    return out
