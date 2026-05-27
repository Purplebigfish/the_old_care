# Elderly Emotional Companion System: End-to-End Technical Overview

This document explains the architecture, protocols, algorithms, and interaction implementation in order from sensors to language models and then to the frontend. The descriptions herein are consistent with the current codebase; if modified in future versions, please refer to the source code.

## 1. Document Purpose
After reading this document, you should be able to answer:
*   What modules does a "wearable device data" packet pass through from system entry to becoming a "companion message"?
*   What is the field-level protocol?
*   How is the semantic state determined?
*   How do the simulator, real-time monitoring page, and companion page work?
*   When a user chats, how do text and physical status simultaneously enter the large model?
*   How is the Prompt assembled, why is it designed this way, and how is the output constrained and parsed?
*   How are language models selected, deployed, and integrated?

## 2. Engineering Overview

### 2.1 One-Sentence Pipeline
Sensor JSON → FastAPI validation and storage → sliding window feature extraction → rule-based semantic state translation → (optional) SQLite latest snapshot → Prompt assembly → LLM adapter → structured response → frontend display / conversation logging.

### 2.2 Logical Architecture (Conceptual Diagram)
```mermaid
flowchart LR
    subgraph sources [Data Sources]
        CLI[Command Line Simulator run_simulator]
        WEB[Simulator Visualization Page inject]
        API[POST /api/ingest]
    end

    subgraph server [FastAPI Service]
        INGEST[Validate SensorPacket]
        DB[(SQLite)]
        SEM[SemanticTranslationEngine]
        SNAP[semantic_snapshots Latest Entry]
        PM[CompanionPromptBuilder]
        LLM[CompanionLLMService + Adapter]
        CM[CompanionManager]
    end

    subgraph ui [Frontend]
        DASH[index Dashboard Polling]
        SIM[simulator-visualization]
        COMP[companion Companion Page]
    end

    CLI --> INGEST
    WEB --> INGEST
    API --> INGEST
    INGEST --> DB
    DB --> SEM
    SEM --> DB
    SNAP --> PM
    CM --> PM
    PM --> LLM
    LLM --> CM
    COMP --> CM
    DASH --> DB
    SIM --> INGEST
```

### 2.3 Technology Stack Summary
| Layer | Technology |
| --- | --- |
| Web Framework | FastAPI |
| Validation & Models | Pydantic (`app/schemas.py`) |
| Persistence | SQLite (`data/phase1_sensor_data.db`) |
| Frontend | Jinja2 Templates + Static JS (Chart.js, etc.) |
| LLM Invocation | urllib HTTP: Ollama `/api/generate` or OpenAI Compatible `/chat/completions` |
| Real-Time UI | HTTP Polling (not WebSocket) |

## 3. Key Repository Paths
| Path | Responsibility |
| --- | --- |
| `app/main.py` | Routes: `/api/ingest`, `/api/dashboard`, `/api/companion/*`, simulator control, etc. |
| `app/schemas.py` | `SensorPacket`, semantics and simulator, companion-related request bodies |
| `app/semantic_engine.py` | Semantic translation: feature extraction + state inference + prompt_trigger |
| `app/repository.py` | Reading/writing sensor records, semantic snapshots, companion messages |
| `app/companion_manager.py` | User messages, proactive triggering strategy, cooldown & snooze |
| `app/llm/prompt_builder.py` | Prompt assembly (two sets: proactive & dialogue) |
| `app/llm/service.py` | External `generate_reply` / `generate_chat_reply` |
| `app/llm/adapters.py` | Mock / Ollama / OpenAI Compatible adapters & JSON parsing |
| `app/llm/types.py` | `SemanticContext`, `UserProfile`, `PromptPackage`, `CompanionReply` |
| `app/config.py` | Window length, sedentary threshold, LLM provider, environment variable defaults |
| `simulator/scenarios.py` | `SimulatorEngine`: profile / anomaly and synthetic data packets |
| `simulator/run_simulator.py` | Command-line loop POSTing to `/api/ingest` |
| `static/app.js` | Homepage dashboard: periodic requests to `/api/dashboard` |
| `static/companion.js` | Companion page: session polling + proactive checks |
| `static/simulator_visualization.js` | Simulator console, injection, auto-send packets, etc. |

## 4. End-to-End Data Flow

### 4.1 Main Path: Single Sensor Data Entry
*   **Entry:** `POST /api/ingest`, request body is JSON, parsed into a `SensorPacket` (Pydantic).
*   **Processing Function:** `process_sensor_packet(packet)` (`app/main.py`).
*   **Storage:** `insert_sensor_packet(packet)` → `sensor_records` table.
*   **Fetch Window:** `fetch_recent_packets_for_device(device_id, SEMANTIC_WINDOW_SIZE)`, default window is 60 entries (`SEMANTIC_WINDOW_SIZE` in `app/config.py`).
*   **Semantic Calculation:** `semantic_engine.build_semantic_state(packet_window, previous_state)`, where `previous_state` is the previous semantic snapshot (for change detection and trigger logic).
*   **Semantic Storage:** `insert_semantic_snapshot(semantic_state)` → `semantic_snapshots` table.
*   **Return:** HTTP JSON containing `semantic_state`, etc., for caller (e.g., injection interface) display.

### 4.2 Simulator Visualization Path
The page calls `POST /api/simulator/inject`. The server uses `SimulatorControlService` to generate several packets, calling `process_sensor_packet` for each, sharing the same processing chain as `/api/ingest`.

### 4.3 Command-Line Simulator Path
`run_simulator.py` POSTs JSON to the default configurable `http://127.0.0.1:8000/api/ingest`, fields must conform to `SensorPacket`.

### 4.4 Companion & LLM Path (Two Sub-paths)

**A. Proactive Companion (No New User Input)**
*   Frontend periodically calls `POST /api/companion/proactive-check` (see `static/companion.js`).
*   `CompanionManager.maybe_trigger_proactive_message(fetch_latest_semantic_snapshot())`: determines if a trigger should occur based on the semantic snapshot and policy; if triggered, calls `CompanionLLMService.generate_reply(semantic_snapshot, recent_messages, style_hint)`.
*   `CompanionPromptBuilder.build_prompt_package` assembles system + user (JSON context), passed to the adapter to call the model.
*   After successful parsing, writes to `companion_messages` (`proactive_check_in`).

**B. User Sends a Message**
*   User submits form → `POST /api/companion/message`, body `{ "content": "..." }`.
*   `CompanionManager.handle_user_message`: first inserts a user message; then `fetch_latest_semantic_snapshot()` retrieves the latest semantic snapshot from the database; calls `generate_chat_reply(semantic_snapshot, user_message, conversation_history)`.
*   Assembles a dialogue-specific prompt (containing `latest_user_message` and the same set of `semantic_context`), after calling the model, inserts the assistant's reply.

**Key Point:** User text and physiological data are not two independent HTTP requests merged together. Instead, on the server side, when reading from the database, the "latest semantic snapshot" and the "user's content" are merged into the user-side JSON of the same LLM request.

## 5. Data Format Definition: Sensor Packet `SensorPacket`
Defined in: `app/schemas.py` → `SensorPacket`.

### 5.1 Field Description (Protocol Level)
| Field | Type/Constraint | Meaning |
| --- | --- | --- |
| `device_id` | String | Device identifier |
| `timestamp` | datetime (ISO 8601 JSON) | Sampling time |
| `source` | Literal, default 'simulator' | Data source |
| `battery` | 0–100 | Battery level (%) |
| `heart_rate` | 20–220 | Heart rate (bpm) |
| `spo2` | 50–100 | Blood oxygen (%) |
| `blood_pressure_systolic` / `diastolic` | Integer, range specified in model | Blood pressure |
| `steps` | ≥0 | Step count |
| `daily_active_minutes` | ≥0 | Daily active minutes |
| `activity_label` | String | e.g., resting / walking / sleeping / falling |
| `activity_duration_seconds` | ≥0 | Duration in seconds of the current activity (used by the semantic layer to infer low activity duration) |
| `motion_intensity` | 0.0–1.0 | Motion intensity |
| `sleep_stage` | String | e.g., awake / light_sleep |
| `sleep_duration_hours` | 0–24 | Sleep-related duration in hours |
| `wrist_temperature` | 20–45 | Wrist temperature (°C) |
| `acc_x/y/z`, `gyro_x/y/z` | float | Accelerometer, gyroscope |
| `anomaly` | String, default none | Anomaly type marked by simulator or device |
| `event_label` | String, default none | e.g., fall_detected, heart_rate_warning |

Invalid fields will return a validation error at the FastAPI/Pydantic layer and will not enter business logic.

### 5.2 Relation to Phase One Memo
The simplified JSON example in the planning document shares the same conceptual framework as the extended version in this repository: building upon the MVP by adding blood pressure, step count, sleep, wrist temperature, etc., to facilitate paper writing and demo presentations showcasing multimodal vital signs.

## 6. Semantic Layer Output: Snapshot Structure
The semantic engine outputs a dictionary (corresponding to `SemanticSnapshot`), main fields include:

| Field | Meaning |
| --- | --- |
| `timestamp` / `device_id` | From the latest packet in the window |
| `activity` | High-level activity: resting / walking / sleeping / sedentary / post_fall_monitoring, etc. |
| `event_label` | Event: none / fall_detected / heart_rate_warning / spo2_warning / temperature_warning, etc. |
| `physical_state` | Physical state label: normal / inactive / emergency / low_spo2 / tachycardia / high_stress / sleeping, etc. |
| `risk_level` | low / medium / high |
| `confidence` | 0–1 confidence score |
| `prompt_trigger` | Whether allowed to enter the "trigger set" considered by the companion strategy (see next section) |
| `state_summary` | Short text summary for model and human reading |
| `reason_codes` | List of rules that were matched, useful for debugging and explaining in papers |
| `features` | Window statistical features (mean, variance, low activity duration in seconds, etc.) |
| `window_packets` | Each raw sample within the current analysis window (consistent with `SEMANTIC_WINDOW_SIZE`, in chronological order from oldest to newest), core columns correspond to `SensorPacket`, for use by the LLM and debugging |

Upon storage, `features`, `reason_codes`, and `window_packets` are written into SQLite as JSON (the `window_packets` column is stored as `window_packets_json`, see `repository.py`).

## 7. Semantic Translation Layer: Principles and Logic
Implementation Class: `SemanticTranslationEngine` (`app/semantic_engine.py`).

### 7.1 Sliding Window and Feature Extraction
*   Fetch the most recent `SEMANTIC_WINDOW_SIZE` records for the same `device_id`.
*   `_extract_features` calculates: mean/variance/increment of heart rate, SpO2, mean of blood pressure, motion statistics, peak and mean magnitude of acceleration/gyroscope, number of consecutive low-motion samples, sleep-related duration, `latest_*` labels, etc.
*   `_estimate_heart_rate_baseline`: estimates resting heart rate on the subset of "low motion + awake + not excessively high heart rate"; if insufficient samples, uses the configuration item `DEFAULT_HEART_RATE_BASELINE` (72).

### 7.2 State Inference Order (Rule Chain)
`_infer_state` performs fixed priority short-circuit judgment (first match wins). Typical order includes:
*   Fall-related: `anomaly` / `event_label` / acceleration and gyroscope peak thresholds (e.g., `acc_magnitude_peak >= 18` and `gyro_magnitude_peak >= 5`).
*   Low blood oxygen: `spo2` or `low_spo2` anomaly.
*   Bradycardia.
*   Wrist temperature ≥ 38°C: can be combined with high heart rate to escalate to high risk.
*   Tachycardia: includes "severe" branch and the "low motion + high heart rate" pattern indicating `high_stress`.
*   Sleep: non-"awake" sleep stage and low motion or sufficient sleep duration.
*   Sedentary: low motion duration ≥ `SEDENTARY_DURATION_THRESHOLD_SECONDS` (default 120). Implemented by counting consecutive low-motion samples backwards from the latest packet in the window, taking the maximum with the latest packet's `activity_duration_seconds`; at an injection frequency of ~1 packet/second, this value can be approximately understood as "seconds".
*   Walking: motion and step count increment.
*   Default: `resting` + `normal`.

Each branch is attached with `reason_codes` and heuristic `confidence` values.

### 7.3 Meaning of `prompt_trigger`
`_should_trigger_prompt`:
*   If `risk_level` is `medium` / `high`, or `event_label != "none"` → true.
*   Otherwise: if there is no historical snapshot, only true when `sedentary` / `sleeping` is true; if there is history, true if `activity` / `event` / `risk` has changed relative to the previous snapshot → true.

This is used to reduce meaningless interruptions during periods of "completely stable and low-risk", while ensuring risks and events are visible to downstream strategies.

## 8. Relationship between State Recognition and "Companion Trigger" Strategy
*   The **Semantic Engine** is responsible for obtaining `activity`, `risk_level`, `event_label`, `prompt_trigger`, `confidence`, etc., from the data.
*   The **CompanionManager** (`app/companion_manager.py`) is responsible for deciding whether to call the LLM to send a proactive message at this moment, related to cooldown, signature deduplication, and snooze:
    *   If `prompt_trigger` is false or `confidence` is below the policy's `minimum_confidence` → do not trigger.
    *   **High Risk:** `fall_detected` / `post_fall_monitoring` or `risk_level == high` → trigger key `high_risk:...`, cooldown `high_risk_cooldown_seconds` (default 120).
    *   **Warning Class:** specific `physical_state` or `risk_level == medium` → `warning:...`, cooldown `warning_cooldown_seconds` (default 300).
    *   **Inactivity:** `activity == "sedentary"` and `low_motion_duration_seconds` in features ≥ `inactivity_trigger_seconds` (default 120) → `inactive:sedentary`, cooldown `inactivity_cooldown_seconds` (default 600).
*   The same semantic signature appearing repeatedly within the cooldown period → no duplicate generation (`_semantic_signature` uses timestamp, activity, physical_state, event_label).
*   **Remind Later:** `remind_later` sets a snooze, preventing triggers for `remind_later_seconds`.
*   **Design Principle (consistent with the planning document):** Risk assessment and the decision of whether to speak are controlled by rules and policies; the LLM is primarily responsible for generating natural, appropriate, and structured expressions, avoiding completely delegating safety decisions to the model.

## 9. Data Reception and Transmission Service Principles

### 9.1 Receiving
*   HTTP POST, not long-connection push.
*   Gateway path: `/api/ingest`.
*   Validation: `SensorPacket`.
*   Side effect: write to sensor table → calculate semantics → write to semantic table.

### 9.2 Query APIs (for frontend and other tools)
*   `GET /api/dashboard`: Recent sensor history, semantic history, counts, latest entry, etc.
*   `GET /api/semantic/latest`: Only the latest semantic snapshot.
*   `GET /api/llm/protocol`: Documented input/output contract (field list).
*   `GET /api/llm/preview`: Use the current latest semantic snapshot to assemble a `PromptPackage` (without calling the model), for debugging.

## 10. Real-Time Monitoring Principles and Implementation

### 10.1 Homepage (`/` → `index.html` + `static/app.js`)
*   Implementation: `setInterval(refreshDashboard, 2000)`, fetching `/api/dashboard` every 2 seconds.
*   Display: Latest packet JSON, historical table, Chart.js line charts (heart rate, SpO2, systolic pressure, motion intensity, wrist temperature), latest semantic state, and `reason_codes` tags.

### 10.2 Simulator Visualization Page
*   Configures profiles/anomalies via multiple APIs, injects data packets, reads/writes presets, synchronizes `workspace`; can automatically inject periodically (see `setInterval` in `simulator_visualization.js`).
*   Dashboard data also relies on `/api/dashboard` polling (similar to the homepage).
*   **Note:** The current engineering implementation does not use WebSocket; "real-time" is achieved by short-period polling, which is simple to deploy but involves a trade-off between latency and request frequency.

## 11. Simulator Principles and Operation Logic

### 11.1 Core Class `SimulatorEngine` (`simulator/scenarios.py`)
*   **Profile:** `resting` / `walking` / `sleeping`, determines base heart rate, SpO2, motion, IMU noise patterns, `activity_label`, `sleep_stage`, etc.
*   **Anomaly:** `none` / `low_spo2` / `bradycardia` / `tachycardia` / `fall`.
*   `next_packet()`: tick increments → generates profile base → `_apply_anomaly` overrides anomaly fields → appends `device_id`, `timestamp` (UTC ISO), `source='simulator'`.
*   **Fall Simulation:** When `fall` occurs, the first few frames (`fall_frames_remaining`) generate high motion, large acceleration/gyroscope, `fall_detected`; afterward, it automatically switches to `fall_recovery` + `post_fall_monitoring` and low motion.

### 11.2 Two Driving Methods
| Method | Description |
| --- | --- |
| **Command Line** | `run_simulator.py` loops POSTing to `/api/ingest` |
| **Server-Side Built-in** | `SimulatorControlService` holds an engine instance, stepped by interfaces like `/api/simulator/inject` |

### 11.3 "Manual Override" on the Visualization Page
`apply_simulator_overrides` (`main.py`) merges user overrides before injection and maintains consistency between fields such as blood pressure, sleep, and falls (e.g., linking diastolic pressure when only systolic is changed).

## 12. Language Model Selection, Deployment, and Integration

### 12.1 Configuration Entry (`app/config.py`)
*   `LLM_PROVIDER`: Environment variable, default `ollama`; options include `mock`, `openai_compatible` (see `adapters.create_model_adapter`).
*   `LLM_MODEL_NAME`: Default `BioMistral-7B` (consistent with cloud vLLM `--served-model-name` and OpenAI compatible path). If using Ollama, change to a locally pulled tag name, or switch to `mock` / cloud `openai_compatible`.
*   `OLLAMA_BASE_URL`: Default `http://127.0.0.1:11434`.
*   **OpenAI Compatible:** `OPENAI_COMPATIBLE_BASE_URL`, `OPENAI_COMPATIBLE_API_KEY`, timeouts, etc.

### 12.2 Integration Principles
*   `CompanionLLMService` depends only on the unified `PromptPackage` and `AdapterResponse`, decoupled from the specific backend.
*   **Ollama:** `POST {base}/api/generate`, body contains `system`, `prompt`, `format: "json"`, `options.temperature`, etc.
*   **OpenAI Compatible:** `POST {base}/chat/completions`, `messages` is system + user, `response_format: { "type": "json_object" }`.

### 12.3 Cloud Deployment (Repository Scripts)
*   Scripts in `scripts/cloud/` launch a remote vLLM and this FastAPI with one command; local tunnel access to the web. Model files and `LLM_PROVIDER`, etc., are based on the deployment environment `.env`. Details in `README.md` and cloud script comments.

### 12.4 Mock Mode
*   `MockModelAdapter` does not initiate network requests, returns fixed-style `CompanionReply` based on the semantic state, used for demonstrations and testing without GPU/no network.

## 13. Prompt Structure, Assembler, and Protocol Version

### 13.1 Protocol Version
`PromptPackage.protocol_version = "phase3.v1"` (`app/llm/types.py`).

### 13.2 Two Types of Assembly (`CompanionPromptBuilder`)
| Method | Purpose | System Prompt Focus | User Side Main Content |
| --- | --- | --- | --- |
| `build_prompt_package` | Proactive companionship | Care based on sensor context, English, JSON key name constraints | `semantic_context`, `recent_messages`, `response_style_hint`, `task` (determined by `_resolve_task_instruction`) |
| `build_chat_prompt_package` | After user sends a message | Dialogue scenario, short sentences, elderly-friendly | Same `semantic_context` + `conversation_history` + `latest_user_message` + `task.goal` and `preferred_intent` |

### 13.3 User-Side Payload Shape
The user message body is a JSON string (`json.dumps(..., indent=2)`), containing:
*   `user_profile` (currently mostly default `UserProfile` in code)
*   `semantic_context` (composed of latest semantic snapshot fields as `SemanticContext`)
*   `local_time_context` (current time in UTC+8, time of day morning/afternoon/evening/night)
*   **Proactive:** `recent_messages`, `response_style_hint`, `task`, `response_requirements`
*   **Dialogue:** `conversation_history`, `latest_user_message`, `task`, `response_requirements`

### 13.4 Output JSON Schema (Conceptual)
`DEFAULT_OUTPUT_SCHEMA` (`prompt_builder.py`) aligns with `CompanionReply` (`types.py`). **Required:** `reply_text`, `tone`, `intent`, `urgency`, `should_speak`; **Optional:** `follow_up_question`, `safety_note`. Enumerations like `tone`, `intent`, `urgency` have literal constraints in the Pydantic model; the adapter layer also has normalization to tolerate slight model deviations.

### 13.5 Why This Prompt Design? (Design Rationale)
*   **Separate system and user:** System fixes "role, safety boundaries, output format"; User carries variable structured context, facilitating log recording, replay, and A/B adjustments without modifying the long system text.
*   **Semantics into JSON, not prose:** Reduces the chance of the model overlooking fields; corresponds one-to-one with `SemanticContext`, facilitating debugging with `/api/llm/preview` and describing "structured intermediate representation" in papers.
*   **Enforce English and short sentences:** Unifies evaluation and demonstration language; lowers comprehension cost for the elderly (repeated constraint in both system/user).
*   **Explicitly prohibit diagnosis, avoid template-like tone:** Reduces risk of medical misinformation; improves naturalness ("don't always start with I noticed," etc.).
*   **UTC+8 time context:** Prevents the model from misinterpreting raw epoch/ISO as local routine, facilitates generating timely greetings or suggestions.
*   **Tasks and intents guided by rules:** `_resolve_task_instruction` / `_resolve_chat_intent` gives `preferred_intent` based on `event_label`, `physical_state`, `activity`, and user keywords (like help/pain), reducing security and style drift caused by the model's free-form generation.
*   **JSON-only output:** Facilitates `CompanionReply` validation, stores metadata in the database, allows the frontend to display only `reply_text` while retaining `intent`/`urgency` for analysis.

### 13.6 Prompt Example (Dialogue Path, Structural Illustration)
The following is a simplified illustrative example; the actual request is dynamically generated by code.

**System (excerpt):**
```
You are an elderly-friendly companion assistant...
Return only valid JSON using these exact keys:
reply_text, tone, intent, urgency, should_speak, follow_up_question, safety_note.
```

**User (JSON string, excerpt):**
```json
{
  "user_profile ": {
    "user_id ": "default_elderly_user ",
    "preferred_name ": " ",
    ...
  },
  "semantic_context ": {
    "activity ": "sedentary ",
    "event_label ": "none ",
    "physical_state ": "inactive ",
    "risk_level ": "low ",
    "confidence ": 0.85,
    "state_summary ": "activity=sedentary, physical_state=inactive, heart_rate=72, spo2=98, inactive_for=3min ",
    "reason_codes ": [
      "prolonged_inactivity "
    ],
    "features ": {
      "low_motion_duration_seconds ": 180,
      ...
    }
  },
  "conversation_history ": [
    {
      "role ": "user ",
      "message_type ": "user_message ",
      "content ": "... ",
      ...
    }
  ],
  "latest_user_message ": "My legs feel stiff. ",
  "local_time_context ": {
    "timezone ": "UTC+8 ",
    "time_of_day ": "afternoon ",
    ...
  },
  "task ": {
    "goal ": "Reply directly to the user's message while staying aware of the sensor-derived context. ",
    "preferred_intent ": "check_in "
  },
  "response_requirements ": [
    "Use English only ",
    ...
  ]
}
```

As shown: the user's original message is in `latest_user_message`; physical and behavioral states are in `semantic_context` and `state_summary` / `features`, all arriving at the model in the same request.

## 14. Constraining Model Output Format: Implementation Methods
*   **Prompt Layer:** System + `response_requirements` repeatedly emphasize outputting only JSON and the exact key names.
*   **API Layer:**
    *   Ollama: `"format": "json"`.
    *   OpenAI Compatible: `response_format: { "type": "json_object" }`.
*   **Parsing Layer (`adapters.py`):**
    *   `json.loads`; if fails, attempt to extract the first `{...}` from the text (`_extract_json_object`), accommodating occasional model markdown wrapping.
    *   `_coerce_reply`: if `reply_text` already exists, perform enumeration normalization; otherwise, attempt to fall back on keys like `message`/`text`/`response` and complete `tone/intent/urgency` based on the semantic context.
*   **Business Layer:** If `CompanionReply` validation fails, the entire reply is considered a failure, and the companion page uses a fallback message.

## 15. Frontend and Interaction (Detailed Companion Page Explanation)
Page: `/companion` + `static/companion.js` (styles and HTML in `templates/companion.html`).

### 15.1 Initial Screen and Polling
*   `refreshSession()` → `GET /api/companion/session`: fetches message list, latest semantic, `trigger_state`, policy settings.
*   `setInterval(refreshSession, 8000)`: synchronizes session and semantic summary every 8 seconds.

### 15.2 Proactive Companion Trigger
*   `setTimeout(checkProactiveTrigger, 1500)`: first check approximately 1.5 seconds after entering the page.
*   `setInterval(checkProactiveTrigger, 20000)`: checks every 20 seconds by calling `POST /api/companion/proactive-check`.
*   That is: proactive messages are driven by timers, not WebSocket pushes.

### 15.3 User Sends Text
*   Form submit or quick button → `sendMessage(text)` → `POST /api/companion/message`, body `{"content": text}`.
*   Waits for response then `renderMessages` refreshes the list; clears the input box.

### 15.4 Policy and Buttons
*   **"Save Policy"** → `POST /api/companion/policy`, corresponding to `CompanionPolicySettings` fields (cooldown, minimum confidence, sedentary seconds, `proactive_style_hint`, etc.).
*   **"Read / Remind Later"** → `POST /api/companion/proactive-action`, affects cooldown and snooze.
*   **"Clear History"**, **"Reset Data State"**, etc., call corresponding APIs, used for demonstration reset.

### 15.5 How User Text Reaches the Language Model (Step-by-Step)
1.  Browser HTTP POST sends `content` to the server.
2.  Server writes the user message to `companion_messages`.
3.  Server separately executes `fetch_latest_semantic_snapshot()` (the latest semantic row almost simultaneous with this POST).
4.  `CompanionPromptBuilder.build_chat_prompt_package` writes the **semantic snapshot** and `latest_user_message` into the same user JSON payload.
5.  The adapter invokes the LLM, the returned JSON → parsed into `CompanionReply` → assistant message written to the database → response returned to the frontend.

### 15.6 How the Language Model Simultaneously "Sees" User Speech and Physical Data
In the same Chat request:
*   The system defines the role and format.
*   The user's content is a single JSON payload, which simultaneously contains:
    *   `latest_user_message` (user's original words)
    *   `semantic_context` (activity, risk, event, summary, features, etc.)
Therefore, the model can perform joint reasoning without a second request; it's not a two-hop RAG of "check vitals first, then check speech," but a single prompt with structured multi-field input.

## 16. Database and Runtime Storage (Brief)
*   **SQLite:** Sensor records, semantic snapshots, companion messages (see `app/database.py` and `repository.py`).
*   `data/runtime_store.json`: Simulator workspace, custom presets, companion policies, etc. (`app/runtime_store.py`), retains demo state across service restarts.

## 17. Debugging and Self-Checklist
*   Can data be received: `POST /api/ingest` or use the simulator page to inject.
*   Is the semantic state changing: `GET /api/semantic/latest` or the dashboard.
*   Is the Prompt as expected: `GET /api/llm/preview`.
*   Is the model accessible: `GET /api/llm/health`.
*   Is the companion being triggered: lower `inactivity_trigger_seconds` or inject a fall scenario, observe the return value of `/api/companion/proactive-check`.

## 18. Relationship Between This Document and the Code
If the code changes, please prioritize checking:
*   `app/main.py` routes and `process_sensor_packet`
*   `app/semantic_engine.py` rule chain
*   `app/companion_manager.py` triggering and cooldown
*   `app/llm/prompt_builder.py` and `adapters.py`

This document was compiled based on the current repository implementation; the title and chapter structure are designed to facilitate citation in the "System Design and Implementation" section of a paper.