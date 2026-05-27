from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timezone


PROFILES = ('resting', 'walking', 'sleeping')
ANOMALIES = ('none', 'low_spo2', 'bradycardia', 'tachycardia', 'fall')


@dataclass
class SimulatorState:
    profile: str = 'resting'
    anomaly: str = 'none'
    step_count: int = 0
    active_minutes: int = 0
    activity_duration_seconds: int = 0
    sleep_duration_hours: float = 0.0
    battery: int = 100
    fall_frames_remaining: int = 0
    day_key: str = ""


class SimulatorEngine:
    def __init__(self, device_id: str = 'simulator_band_001') -> None:
        self.device_id = device_id
        self._tick = 0
        self.state = SimulatorState()

    def set_profile(self, profile: str) -> None:
        if profile not in PROFILES:
            raise ValueError(f'Unsupported profile: {profile}')
        if self.state.profile != profile:
            self.state.activity_duration_seconds = 0
        self.state.profile = profile
        if profile != 'sleeping':
            self.state.sleep_duration_hours = 0.0
            if self.state.sleep_duration_hours < 0:
                self.state.sleep_duration_hours = 0.0

    def set_anomaly(self, anomaly: str) -> None:
        if anomaly not in ANOMALIES:
            raise ValueError(f'Unsupported anomaly: {anomaly}')
        self.state.anomaly = anomaly
        if anomaly == 'fall':
            self.state.fall_frames_remaining = 4

    def next_packet(self) -> dict:
        now = datetime.now(timezone.utc)
        today_key = now.date().isoformat()
        if self.state.day_key != today_key:
            # Daily counters on wearables are typically reset each day.
            self.state.day_key = today_key
            self.state.step_count = 0
            self.state.active_minutes = 0
        self._tick += 1
        profile_data = self._profile_payload()
        packet = self._apply_anomaly(profile_data)
        packet['device_id'] = self.device_id
        packet['timestamp'] = now.isoformat()
        packet['source'] = 'simulator'
        packet['battery'] = self.state.battery
        packet['steps'] = self.state.step_count
        packet['daily_active_minutes'] = self.state.active_minutes
        packet['activity_duration_seconds'] = self.state.activity_duration_seconds
        packet['sleep_duration_hours'] = round(self.state.sleep_duration_hours, 2)
        return packet

    def _profile_payload(self) -> dict:
        profile = self.state.profile
        self.state.activity_duration_seconds += 1
        self.state.battery = max(40, self.state.battery - (1 if self._tick % 1800 == 0 else 0))

        if profile == 'resting':
            motion = random.uniform(0.03, 0.12)
            heart_rate = random.randint(66, 78)
            spo2 = random.randint(97, 99)
            bp_sys = random.randint(118, 128)
            bp_dia = random.randint(72, 82)
            wrist_temperature = round(random.uniform(33.0, 33.8), 1)
            sleep_stage = 'awake'
            # Resting keeps daily steps unchanged unless user explicitly injects walking.
            acc_x = round(random.uniform(-0.15, 0.15), 2)
            acc_y = round(random.uniform(-0.12, 0.12), 2)
            acc_z = round(random.uniform(9.62, 9.92), 2)
            gyro_x = round(random.uniform(-0.02, 0.02), 3)
            gyro_y = round(random.uniform(-0.02, 0.02), 3)
            gyro_z = round(random.uniform(-0.02, 0.02), 3)
            activity_label = 'resting'
        elif profile == 'walking':
            cycle = math.sin(self._tick / 2.0)
            motion = random.uniform(0.35, 0.65)
            heart_rate = random.randint(82, 96)
            spo2 = random.randint(96, 99)
            bp_sys = random.randint(120, 134)
            bp_dia = random.randint(74, 86)
            wrist_temperature = round(random.uniform(33.6, 34.5), 1)
            sleep_stage = 'awake'
            # Deterministic cadence for demo stability.
            self.state.step_count += 2
            self.state.active_minutes += 1 if self._tick % 60 == 0 else 0
            acc_x = round(0.7 * cycle + random.uniform(-0.2, 0.2), 2)
            acc_y = round(0.5 * math.cos(self._tick / 2.0) + random.uniform(-0.2, 0.2), 2)
            acc_z = round(9.4 + 0.6 * abs(cycle) + random.uniform(-0.15, 0.15), 2)
            gyro_x = round(random.uniform(-0.8, 0.8), 3)
            gyro_y = round(random.uniform(-0.6, 0.6), 3)
            gyro_z = round(random.uniform(-0.5, 0.5), 3)
            activity_label = 'walking'
        else:
            motion = random.uniform(0.0, 0.05)
            heart_rate = random.randint(56, 66)
            spo2 = random.randint(95, 98)
            bp_sys = random.randint(108, 118)
            bp_dia = random.randint(66, 76)
            wrist_temperature = round(random.uniform(32.6, 33.2), 1)
            sleep_stage = random.choice(['light_sleep', 'deep_sleep', 'rem'])
            self.state.sleep_duration_hours = min(12.0, self.state.sleep_duration_hours + (1 / 3600))
            # Sleeping should not accumulate steps.
            acc_x = round(random.uniform(-0.08, 0.08), 2)
            acc_y = round(random.uniform(-0.08, 0.08), 2)
            acc_z = round(random.uniform(9.7, 9.9), 2)
            gyro_x = round(random.uniform(-0.01, 0.01), 3)
            gyro_y = round(random.uniform(-0.01, 0.01), 3)
            gyro_z = round(random.uniform(-0.01, 0.01), 3)
            activity_label = 'sleeping'

        return {
            'heart_rate': heart_rate,
            'spo2': spo2,
            'blood_pressure_systolic': bp_sys,
            'blood_pressure_diastolic': bp_dia,
            'activity_label': activity_label,
            'motion_intensity': round(motion, 2),
            'sleep_stage': sleep_stage,
            'wrist_temperature': wrist_temperature,
            'acc_x': acc_x,
            'acc_y': acc_y,
            'acc_z': acc_z,
            'gyro_x': gyro_x,
            'gyro_y': gyro_y,
            'gyro_z': gyro_z,
            'anomaly': 'none',
            'event_label': 'none',
        }

    def _apply_anomaly(self, packet: dict) -> dict:
        anomaly = self.state.anomaly
        if anomaly == 'low_spo2':
            packet['spo2'] = random.randint(84, 89)
            packet['anomaly'] = 'low_spo2'
            packet['event_label'] = 'spo2_warning'
        elif anomaly == 'bradycardia':
            packet['heart_rate'] = random.randint(42, 52)
            packet['blood_pressure_systolic'] = random.randint(92, 108)
            packet['blood_pressure_diastolic'] = random.randint(58, 68)
            packet['anomaly'] = 'bradycardia'
            packet['event_label'] = 'heart_rate_warning'
        elif anomaly == 'tachycardia':
            packet['heart_rate'] = random.randint(110, 132)
            packet['blood_pressure_systolic'] = random.randint(132, 148)
            packet['blood_pressure_diastolic'] = random.randint(82, 96)
            packet['anomaly'] = 'tachycardia'
            packet['event_label'] = 'heart_rate_warning'
        elif anomaly == 'fall':
            if self.state.fall_frames_remaining > 0:
                packet['motion_intensity'] = round(random.uniform(0.85, 1.0), 2)
                packet['acc_x'] = round(random.uniform(-12.0, 12.0), 2)
                packet['acc_y'] = round(random.uniform(-12.0, 12.0), 2)
                packet['acc_z'] = round(random.uniform(0.5, 24.0), 2)
                packet['gyro_x'] = round(random.uniform(-8.0, 8.0), 3)
                packet['gyro_y'] = round(random.uniform(-8.0, 8.0), 3)
                packet['gyro_z'] = round(random.uniform(-8.0, 8.0), 3)
                packet['activity_label'] = 'falling'
                packet['anomaly'] = 'fall'
                packet['event_label'] = 'fall_detected'
                self.state.fall_frames_remaining -= 1
            else:
                self.state.anomaly = 'none'
                packet['activity_label'] = 'post_fall_stillness'
                packet['motion_intensity'] = round(random.uniform(0.0, 0.03), 2)
                packet['anomaly'] = 'fall_recovery'
                packet['event_label'] = 'post_fall_monitoring'
        return packet
