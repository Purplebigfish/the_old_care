# Appendix Tables and Field Reference

## 1. Raw sensor data fields

| Field | Meaning | Example |
| --- | --- | --- |
| `device_id` | Device identifier | `simulator_band_001` |
| `timestamp` | Data timestamp | `2026-03-24T07:00:00+00:00` |
| `battery` | Battery level | `86` |
| `heart_rate` | Heart rate | `72` |
| `spo2` | Blood oxygen (SpO2) | `98` |
| `blood_pressure_systolic` | Systolic blood pressure | `122` |
| `blood_pressure_diastolic` | Diastolic blood pressure | `78` |
| `steps` | Steps | `4200` |
| `daily_active_minutes` | Daily active minutes | `46` |
| `activity_label` | Current activity label | `walking` |
| `activity_duration_seconds` | Activity duration | `1500` |
| `motion_intensity` | Motion intensity | `0.58` |
| `sleep_stage` | Sleep stage | `deep_sleep` |
| `sleep_duration_hours` | Sleep duration (hours) | `6.4` |
| `wrist_temperature` | Wrist temperature | `38.4` |
| `acc_x / acc_y / acc_z` | 3-axis acceleration | `11.2 / -8.8 / 21.4` |
| `gyro_x / gyro_y / gyro_z` | 3-axis angular velocity | `7.2 / -6.3 / 5.7` |
| `anomaly` | Raw anomaly type | `fall` |
| `event_label` | Raw event label | `fall_detected` |

## 2. Semantic state object fields

| Field | Meaning |
| --- | --- |
| `activity` | Activity semantic label, e.g. `resting`, `walking`, `sleeping`, `sedentary` |
| `event_label` | Event recognized by the semantic layer, e.g. `fall_detected`, `temperature_warning` |
| `physical_state` | Physical state, e.g. `normal`, `high_temperature`, `low_spo2`, `tachycardia` |
| `risk_level` | Risk level, typically `low`, `medium`, `high` |
| `confidence` | Confidence of the current judgment |
| `prompt_trigger` | Whether it is worth entering the proactive reminder decision |
| `state_summary` | State summary |
| `reason_codes` | Reason codes for triggered rules |
| `features` | Sliding-window feature results |

## 3. Scenario preset table

| Preset | Purpose | Key characteristics |
| --- | --- | --- |
| `Normal Resting` | Normal resting demo | Normal heart rate, low activity, normal temperature |
| `Walking Exercise` | Walking/exercise demo | Higher motion intensity, increased steps |
| `Night Sleep` | Sleep detection demo | Low activity, sleep stage active |
| `Fall Event` | Fall detection demo | High acceleration, high angular velocity, fall label |
| `Fever` | Fever reminder demo | High temperature, elevated heart rate |
| `Anxiety` | Anxiety soothing demo | Elevated heart rate, low activity |
| `Low SpO2` | Low SpO2 alert demo | SpO2 drop |
| `Bradycardia` | Low heart rate demo | Heart rate significantly decreased |
| `Post-fall Stillness` | Post-fall stillness monitoring demo | Low activity, post-fall monitoring label |

## 4. Proactive reminder policy configuration

| Config | Meaning |
| --- | --- |
| `inactivity_trigger_seconds` | Inactivity trigger threshold |
| `minimum_confidence` | Minimum confidence threshold |
| `inactivity_cooldown_seconds` | Cooldown for inactivity reminders |
| `warning_cooldown_seconds` | Cooldown for medium-risk reminders |
| `high_risk_cooldown_seconds` | Cooldown for high-risk reminders |
| `remind_later_seconds` | Delay after the user chooses “remind me later” |
| `proactive_style_hint` | Style hint for proactive reminders |

## 5. Database tables

| Table | Purpose |
| --- | --- |
| `sensor_records` | Stores raw injected/received sensor data |
| `semantic_snapshots` | Stores semantic layer output states |
| `companion_messages` | Stores dialog messages and proactive reminders |

## 6. Page responsibilities

| Page | Purpose |
| --- | --- |
| `Dashboard` | Shows real-time data, semantic states, and trend charts |
| `Simulator Injection Console` | Controls input, replays scenarios, and debugs rules |
| `Companion Page` | Shows companion dialog and proactive reminder interactions |
