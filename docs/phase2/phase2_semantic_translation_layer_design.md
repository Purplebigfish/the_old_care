# Phase 2: Semantic Translation Layer Design and Notes

## Goals

The goal of phase 2 is to convert the raw simulated wearable data received in phase 1 into semantic states that are interpretable, recordable, and consumable by the downstream LLM.

The current implementation uses a common layered design:

- `ingest API`: only receives and validates data
- `repository`: persists raw data and semantic snapshots
- `semantic engine`: extracts sliding-window features and applies rules
- `dashboard API`: aggregates raw data and semantic states

The main advantage is that adding LLM integration, evaluation, or swapping rule logic later does not require changing the ingestion layer.

## Current semantic output

After each new record is stored, the system generates one semantic snapshot based on the most recent window. The output includes:

- `activity`: semantic activity (e.g., `resting`, `walking`, `sleeping`, `sedentary`)
- `event_label`: event label (e.g., `fall_detected`, `spo2_warning`)
- `physical_state`: physical state (e.g., `normal`, `inactive`, `high_stress`)
- `risk_level`: risk level (`low`, `medium`, `high`)
- `confidence`: confidence score
- `prompt_trigger`: whether the dialogue layer should trigger a proactive reminder
- `reason_codes`: list of triggering reasons
- `features`: feature snapshot for the window

## Current feature extraction

The system extracts the following features from the most recent window:

- current heart rate, heart-rate mean, heart-rate variability, delta heart rate
- current SpO2, SpO2 mean
- systolic blood pressure mean
- motion intensity mean/peak/std
- step delta
- acceleration magnitude mean/peak
- gyroscope magnitude mean/peak
- wrist temperature mean
- continuous low-activity duration
- continuous sleep duration
- current activity label, sleep label, simulated anomaly label

## Current rule engine

### 1. Fall detection and post-fall monitoring

Triggers:

- simulator explicitly reports `fall`
- or the latest event is `fall_detected`
- or the window shows unusually high impact peak and angular-velocity peak

Outputs:

- `activity=post_fall_monitoring`
- `physical_state=emergency`
- `risk_level=high`

### 2. Low SpO2

Triggers:

- current SpO2 is <= 90
- or simulator explicitly reports `low_spo2`

Outputs:

- `event_label=spo2_warning`
- `physical_state=low_spo2`

### 3. Bradycardia

Triggers:

- current heart rate is <= 52
- or simulator explicitly reports `bradycardia`

### 4. Tachycardia and high stress

Triggers:

- current heart rate is above the individual's baseline by a threshold
- or simulator explicitly reports `tachycardia`

Refinements:

- if high heart rate comes with low motion, classify as `high_stress`
- if high heart rate comes with exercise, classify as `tachycardia` or exercise-induced high heart rate

### 5. Sleep

Triggers:

- sleep stage is not `awake`
- and motion intensity is very low

### 6. Sedentary

Triggers:

- continuous low activity reaches the threshold
- and not currently sleeping

For demo convenience, the sedentary threshold is currently set to 120 seconds. It can be adjusted later to more realistic values such as 30 minutes to 2 hours.

## Current personalized baseline

The semantic layer includes a simple personalized heart-rate baseline strategy:

- estimate resting heart rate from recent low-motion, awake-state data when possible
- fall back to a default baseline when recent data is insufficient

This is a simplified version of the common "rule engine + lightweight personalization" approach, suitable for a course project and a prototype system.

## New tables

### Raw data table

- `sensor_records`

### Semantic snapshot table

- `semantic_snapshots`

The semantic snapshot table is used for:

- debugging rule outputs
- replaying state changes
- providing structured context to the LLM
- collecting statistics for a paper (state distribution, false positives, case studies)

## New endpoints

### `POST /api/ingest`

After raw data is stored, semantic translation is triggered immediately and the semantic snapshot is written to the database.

### `GET /api/dashboard`

Returns both:

- latest raw data
- raw history
- latest semantic state
- semantic state history

### `GET /api/semantic/latest`

Returns the latest semantic snapshot.

### `GET /api/semantic/history`

Returns semantic state history.

## Dashboard additions

The dashboard now includes:

- current semantic activity
- current physical state
- current risk level
- current semantic confidence
- semantic summary
- reason codes
- semantic feature snapshot
- semantic state history table

## Next steps

Phase 2 now has a fairly complete runnable framework. Next, focus on three items:

1. Tune rule thresholds to better match simulator scenarios and experiment requirements
2. Add cooldowns, debouncing, and alert suppression to reduce frequent oscillations
3. Move to phase 3 and feed semantic snapshots directly into the LLM prompt context
