import math
from typing import Any, Dict, List, Optional, Tuple

from app.config import (
    DEFAULT_HEART_RATE_BASELINE,
    SEDENTARY_DURATION_THRESHOLD_SECONDS,
    SEMANTIC_WINDOW_SIZE,
)


def _mean(values: List[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _std(values: List[float]) -> float:
    if len(values) < 2:
        return 0.0
    avg = _mean(values)
    variance = sum((value - avg) ** 2 for value in values) / len(values)
    return math.sqrt(variance)


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _safe_ratio(numerator: float, denominator: float) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


_LLM_PACKET_FIELDS = (
    "timestamp",
    "device_id",
    "source",
    "battery",
    "heart_rate",
    "spo2",
    "blood_pressure_systolic",
    "blood_pressure_diastolic",
    "steps",
    "daily_active_minutes",
    "activity_label",
    "activity_duration_seconds",
    "motion_intensity",
    "sleep_stage",
    "sleep_duration_hours",
    "wrist_temperature",
    "acc_x",
    "acc_y",
    "acc_z",
    "gyro_x",
    "gyro_y",
    "gyro_z",
    "anomaly",
    "event_label",
)


def _packet_for_llm_window(packet: Dict[str, Any]) -> Dict[str, Any]:
    """One row of raw vitals/IMU for the LLM (same window as semantic features)."""
    out: Dict[str, Any] = {}
    for key in _LLM_PACKET_FIELDS:
        value = packet.get(key)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        out[key] = value
    return out


class SemanticTranslationEngine:
    def build_semantic_state(
        self,
        packets: List[Dict[str, Any]],
        previous_state: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not packets:
            return self._empty_state()

        window = packets[-SEMANTIC_WINDOW_SIZE:]
        latest = window[-1]
        features = self._extract_features(window)
        baseline = self._estimate_heart_rate_baseline(packets)
        features["heart_rate_baseline"] = round(baseline, 2)

        activity, event_label, physical_state, risk_level, confidence, reason_codes = self._infer_state(
            latest,
            features,
        )
        prompt_trigger = self._should_trigger_prompt(activity, event_label, risk_level, previous_state)
        state_summary = self._build_state_summary(activity, event_label, physical_state, latest, features)
        window_packets = [_packet_for_llm_window(p) for p in window]

        return {
            "timestamp": latest["timestamp"],
            "device_id": latest["device_id"],
            "activity": activity,
            "event_label": event_label,
            "physical_state": physical_state,
            "risk_level": risk_level,
            "confidence": round(confidence, 2),
            "prompt_trigger": prompt_trigger,
            "state_summary": state_summary,
            "reason_codes": reason_codes,
            "features": features,
            "window_packets": window_packets,
        }

    def _extract_features(self, packets: List[Dict[str, Any]]) -> Dict[str, Any]:
        heart_rates = [float(packet["heart_rate"]) for packet in packets]
        spo2_values = [float(packet["spo2"]) for packet in packets]
        systolic_values = [float(packet["blood_pressure_systolic"]) for packet in packets]
        motion_values = [float(packet["motion_intensity"]) for packet in packets]
        wrist_temperatures = [float(packet["wrist_temperature"]) for packet in packets]
        step_values = [int(packet["steps"]) for packet in packets]

        acc_magnitudes = []
        gyro_magnitudes = []
        for packet in packets:
            acc_magnitudes.append(
                math.sqrt(
                    float(packet["acc_x"]) ** 2
                    + float(packet["acc_y"]) ** 2
                    + float(packet["acc_z"]) ** 2
                )
            )
            gyro_magnitudes.append(
                math.sqrt(
                    float(packet["gyro_x"]) ** 2
                    + float(packet["gyro_y"]) ** 2
                    + float(packet["gyro_z"]) ** 2
                )
            )

        low_motion_duration_seconds = self._consecutive_duration(
            packets,
            predicate=lambda packet: float(packet["motion_intensity"]) < 0.12,
        )
        sleep_duration_seconds = self._consecutive_duration(
            packets,
            predicate=lambda packet: str(packet["sleep_stage"]) != "awake",
        )
        latest_packet = packets[-1]
        if float(latest_packet["motion_intensity"]) < 0.12:
            low_motion_duration_seconds = max(
                low_motion_duration_seconds,
                int(latest_packet.get("activity_duration_seconds", 0)),
            )
        if str(latest_packet["sleep_stage"]) != "awake":
            sleep_duration_seconds = max(
                sleep_duration_seconds,
                int(float(latest_packet.get("sleep_duration_hours", 0.0)) * 3600),
                int(latest_packet.get("activity_duration_seconds", 0)),
            )

        return {
            "window_size": len(packets),
            "heart_rate_current": int(packets[-1]["heart_rate"]),
            "heart_rate_mean": round(_mean(heart_rates), 2),
            "heart_rate_std": round(_std(heart_rates), 2),
            "heart_rate_delta": round(heart_rates[-1] - heart_rates[0], 2),
            "spo2_current": int(packets[-1]["spo2"]),
            "spo2_mean": round(_mean(spo2_values), 2),
            "blood_pressure_systolic_mean": round(_mean(systolic_values), 2),
            "motion_mean": round(_mean(motion_values), 3),
            "motion_max": round(max(motion_values) if motion_values else 0.0, 3),
            "motion_std": round(_std(motion_values), 3),
            "step_delta": int(step_values[-1] - step_values[0]) if len(step_values) > 1 else 0,
            "acc_magnitude_mean": round(_mean(acc_magnitudes), 3),
            "acc_magnitude_peak": round(max(acc_magnitudes) if acc_magnitudes else 0.0, 3),
            "gyro_magnitude_mean": round(_mean(gyro_magnitudes), 3),
            "gyro_magnitude_peak": round(max(gyro_magnitudes) if gyro_magnitudes else 0.0, 3),
            "wrist_temperature_mean": round(_mean(wrist_temperatures), 2),
            "low_motion_duration_seconds": int(low_motion_duration_seconds),
            "sleep_duration_seconds": int(sleep_duration_seconds),
            "latest_activity_label": str(packets[-1]["activity_label"]),
            "latest_sleep_stage": str(packets[-1]["sleep_stage"]),
            "latest_anomaly": str(packets[-1]["anomaly"]),
            "latest_sensor_event": str(packets[-1]["event_label"]),
        }

    def _estimate_heart_rate_baseline(self, packets: List[Dict[str, Any]]) -> float:
        resting_rates = [
            float(packet["heart_rate"])
            for packet in packets
            if (
                float(packet["motion_intensity"]) < 0.12
                and str(packet["sleep_stage"]) == "awake"
                and float(packet["heart_rate"]) <= 95.0
            )
        ]
        if len(resting_rates) >= 5:
            return _mean(resting_rates)
        return DEFAULT_HEART_RATE_BASELINE

    def _infer_state(
        self,
        latest: Dict[str, Any],
        features: Dict[str, Any],
    ) -> Tuple[str, str, str, str, float, List[str]]:
        reason_codes: List[str] = []
        heart_rate_baseline = float(features["heart_rate_baseline"])
        heart_rate_current = float(features["heart_rate_current"])
        spo2_current = float(features["spo2_current"])
        motion_mean = float(features["motion_mean"])
        motion_max = float(features["motion_max"])
        step_delta = int(features["step_delta"])
        latest_anomaly = str(features["latest_anomaly"])
        latest_sensor_event = str(features["latest_sensor_event"])
        low_motion_duration_seconds = int(features["low_motion_duration_seconds"])
        sleep_duration_seconds = int(features["sleep_duration_seconds"])
        latest_sleep_stage = str(features["latest_sleep_stage"])
        latest_activity_label = str(features["latest_activity_label"])
        latest_motion = float(latest["motion_intensity"])
        latest_wrist_temperature = float(latest.get("wrist_temperature", 0.0))
        wrist_temperature_mean = float(features["wrist_temperature_mean"])
        gyro_peak = float(features["gyro_magnitude_peak"])
        acc_peak = float(features["acc_magnitude_peak"])

        if latest_anomaly in ("fall", "fall_recovery") or latest_sensor_event in ("fall_detected", "post_fall_monitoring") or (
            acc_peak >= 18.0 and gyro_peak >= 5.0
        ):
            confidence = 0.92 if latest_anomaly == "fall" or latest_sensor_event == "fall_detected" else 0.82
            reason_codes.extend(["fall_pattern", "impact_peak"])
            return (
                "post_fall_monitoring",
                "fall_detected" if latest_sensor_event == "fall_detected" or latest_anomaly == "fall" else "post_fall_monitoring",
                "emergency",
                "high",
                confidence,
                reason_codes,
            )

        if spo2_current <= 90 or latest_anomaly == "low_spo2":
            confidence = 0.88 if latest_anomaly == "low_spo2" else 0.8
            reason_codes.extend(["spo2_drop"])
            return (
                "resting" if motion_mean < 0.15 else "walking",
                "spo2_warning",
                "low_spo2",
                "high" if spo2_current <= 88 else "medium",
                confidence,
                reason_codes,
            )

        if heart_rate_current <= 52 or latest_anomaly == "bradycardia":
            confidence = 0.87 if latest_anomaly == "bradycardia" else 0.78
            reason_codes.extend(["heart_rate_low"])
            return (
                "resting",
                "heart_rate_warning",
                "bradycardia",
                "medium",
                confidence,
                reason_codes,
            )

        if latest_wrist_temperature >= 38.0:
            reason_codes.extend(["temperature_high"])
            if heart_rate_current >= max(120.0, heart_rate_baseline + 32.0):
                reason_codes.append("temperature_high_with_high_hr")
                return (
                    "resting" if motion_mean < 0.22 else "walking",
                    "temperature_warning",
                    "high_temperature",
                    "high",
                    0.9,
                    reason_codes,
                )
            return (
                "resting" if motion_mean < 0.22 else "walking",
                "temperature_warning",
                "high_temperature",
                "medium",
                0.84,
                reason_codes,
            )

        if heart_rate_current >= max(110.0, heart_rate_baseline + 28.0) or latest_anomaly == "tachycardia":
            reason_codes.extend(["heart_rate_high"])
            severe_tachycardia = heart_rate_current >= max(130.0, heart_rate_baseline + 40.0)
            if severe_tachycardia:
                reason_codes.append("severe_tachycardia")
                return (
                    "resting" if motion_mean < 0.22 else "walking",
                    "heart_rate_warning",
                    "tachycardia",
                    "high",
                    0.9,
                    reason_codes,
                )
            stress_like_pattern = (
                latest_motion < 0.12
                and motion_mean < 0.18
                and step_delta < 10
                and latest_activity_label in ("resting", "sleeping")
                and latest_wrist_temperature < 38.0
                and wrist_temperature_mean < 37.8
            )
            if stress_like_pattern:
                reason_codes.extend(["low_motion_with_high_hr", "stress_pattern_detected"])
                return (
                    "resting",
                    "heart_rate_warning",
                    "high_stress",
                    "medium",
                    0.88,
                    reason_codes,
                )
            return (
                "walking",
                "heart_rate_warning",
                "tachycardia",
                "medium",
                0.81,
                reason_codes,
            )

        if (
            latest_sleep_stage != "awake"
            and (
                latest_motion < 0.08
                or motion_mean < 0.08
                or latest_activity_label == "sleeping"
                or sleep_duration_seconds >= 300
            )
        ):
            reason_codes.extend(["sleep_stage_detected", "motion_low"])
            confidence = _clamp(0.7 + _safe_ratio(float(features["sleep_duration_seconds"]), 1800.0), 0.7, 0.95)
            return (
                "sleeping",
                "none",
                "sleeping",
                "low",
                confidence,
                reason_codes,
            )

        if low_motion_duration_seconds >= SEDENTARY_DURATION_THRESHOLD_SECONDS and motion_mean < 0.12:
            reason_codes.extend(["prolonged_inactivity"])
            confidence = _clamp(0.72 + _safe_ratio(float(low_motion_duration_seconds), 3600.0), 0.72, 0.92)
            return (
                "sedentary",
                "none",
                "inactive",
                "low",
                confidence,
                reason_codes,
            )

        if motion_mean >= 0.22 and step_delta >= 4:
            reason_codes.extend(["step_increase", "motion_moderate"])
            confidence = _clamp(0.7 + motion_mean * 0.3, 0.7, 0.9)
            return (
                "walking",
                "none",
                "active",
                "low",
                confidence,
                reason_codes,
            )

        reason_codes.append("stable_baseline")
        return (
            "resting",
            "none",
            "normal",
            "low",
            0.72,
            reason_codes,
        )

    def _should_trigger_prompt(
        self,
        activity: str,
        event_label: str,
        risk_level: str,
        previous_state: Optional[Dict[str, Any]],
    ) -> bool:
        if risk_level in ("medium", "high") or event_label != "none":
            return True
        if previous_state is None:
            return activity in ("sedentary", "sleeping")
        return (
            str(previous_state.get("activity")) != activity
            or str(previous_state.get("event_label")) != event_label
            or str(previous_state.get("risk_level")) != risk_level
        )

    def _build_state_summary(
        self,
        activity: str,
        event_label: str,
        physical_state: str,
        latest: Dict[str, Any],
        features: Dict[str, Any],
    ) -> str:
        summary_parts = [
            "activity={0}".format(activity),
            "physical_state={0}".format(physical_state),
            "heart_rate={0}".format(features["heart_rate_current"]),
            "spo2={0}".format(features["spo2_current"]),
        ]
        if event_label != "none":
            summary_parts.append("event={0}".format(event_label))
        if float(latest.get("wrist_temperature", 0.0)) >= 37.8:
            summary_parts.append("wrist_temperature={0}".format(latest["wrist_temperature"]))
        if activity == "sedentary":
            minutes = int(int(features["low_motion_duration_seconds"]) / 60)
            summary_parts.append("inactive_for={0}min".format(minutes))
        if latest.get("sleep_stage") != "awake":
            summary_parts.append("sleep_stage={0}".format(latest["sleep_stage"]))
        return ", ".join(summary_parts)

    def _consecutive_duration(self, packets: List[Dict[str, Any]], predicate) -> int:
        duration = 0
        for packet in reversed(packets):
            if not predicate(packet):
                break
            duration += 1
        return duration

    def _empty_state(self) -> Dict[str, Any]:
        return {
            "timestamp": None,
            "device_id": None,
            "activity": "unknown",
            "event_label": "none",
            "physical_state": "unknown",
            "risk_level": "low",
            "confidence": 0.0,
            "prompt_trigger": False,
            "state_summary": "no data",
            "reason_codes": [],
            "features": {},
            "window_packets": [],
        }
