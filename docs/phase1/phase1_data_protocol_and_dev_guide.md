# Phase 1: Data Protocol and Development Notes

## Scope

This phase implements only:

- Data simulator
- Data ingestion service
- SQLite raw data storage
- Real-time monitoring page

This phase explicitly does not integrate a real wearable. All data comes from the simulator.

## Directory overview

- `docs/planning/`: project planning docs (proposal, dev memo, etc.)
- `docs/reference/`: reference papers and PDFs
- `docs/phase1/`: phase 1 protocol, notes, records
- `app/`: backend code
- `simulator/`: simulator code
- `templates/` and `static/`: frontend pages
- `data/`: runtime data directory

## Data protocol

Each simulated record is sent to the backend using a unified JSON structure:

```json
{
  "device_id": "simulator_band_001",
  "timestamp": "2026-03-24T12:00:00+00:00",
  "source": "simulator",
  "battery": 96,
  "heart_rate": 74,
  "spo2": 98,
  "blood_pressure_systolic": 124,
  "blood_pressure_diastolic": 78,
  "steps": 1365,
  "daily_active_minutes": 42,
  "activity_label": "walking",
  "activity_duration_seconds": 325,
  "motion_intensity": 0.48,
  "sleep_stage": "awake",
  "sleep_duration_hours": 0.0,
  "wrist_temperature": 33.9,
  "acc_x": 0.62,
  "acc_y": -0.18,
  "acc_z": 9.74,
  "gyro_x": 0.21,
  "gyro_y": -0.33,
  "gyro_z": 0.17,
  "anomaly": "none",
  "event_label": "none"
}
```

## Supported baseline profiles

- `resting`: sitting/resting
- `walking`: walking/light activity
- `sleeping`: sleep

## Supported anomaly scenarios

- `none`: no anomaly
- `low_spo2`: low blood oxygen
- `bradycardia`: low heart rate
- `tachycardia`: high heart rate
- `fall`: fall event and post-fall immobility

## Manual simulator control

### Option 1: Specify at startup

```bash
python3 simulator/run_simulator.py --profile walking --anomaly tachycardia
```

### Option 2: Switch in interactive mode

```bash
python3 simulator/run_simulator.py --interactive
```

After starting, you can type:

- `profile resting`
- `profile walking`
- `profile sleeping`
- `anomaly none`
- `anomaly low_spo2`
- `anomaly bradycardia`
- `anomaly tachycardia`
- `anomaly fall`
- `status`
- `quit`

## Backend APIs

### `POST /api/ingest`

Receives one JSON record reported by the simulator and stores it in the database.

### `GET /api/dashboard`

Returns the latest record, recent history, and total record count for the dashboard polling.

### `GET /`

Opens the phase-1 monitoring page.

## Phase 1 acceptance checklist

1. Unified protocol: done
2. Data simulator: done; supports manual anomaly switching
3. Ingestion service: done
4. Data storage: done (SQLite)
5. Real-time visualization: done; page shows live metrics and trend charts

## Suggested next steps

Move to phase 2 and implement the semantic translation layer:

- Extract features from a sliding window
- Generate labels such as `Normal`, `Sedentary`, `High_Stress`, `Fall_Detected` from raw data
- Provide structured context inputs for the LLM
