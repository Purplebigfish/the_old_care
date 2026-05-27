# Elderly Emotional Companion System Prototype

A runnable project based on "sensor data simulation + a semantic translation layer + LLM companion dialogue".
The current version completes the end-to-end path from data injection to companion responses, supporting both local runs and one-click start/stop in the cloud.

## Current Status (by usability)

- End-to-end main pipeline is complete: `simulator/inject -> /api/ingest -> SQLite -> semantic snapshot -> prompt -> LLM adapter -> companion response`
- Three web pages are complete:
  - `/`: real-time monitoring home (vitals + semantic states + history charts)
  - `/simulator-visualization`: simulator visualization and data injection
  - `/companion`: companion chat and proactive trigger policy
- Core semantic rules are complete: `fall_detected`, `low_spo2`, `bradycardia`, `tachycardia`, `high_stress`, `sedentary`, `sleeping`, etc.
- LLM protocol and adapters are complete: `mock`, `ollama`, `openai_compatible`
- Default cloud inference model is a **biomedical 7B-class** model: `BioMistral/BioMistral-7B` (aligned with `LLM_MODEL_NAME=BioMistral-7B` for vLLM's OpenAI-compatible API)
- Semantic snapshots include **`window_packets`**: every raw vitals/IMU sample in the current sliding window is included in `semantic_context` for model input and for debugging via `GET /api/llm/preview`
- Optional **SMTP email alerts**: the local process can send emails on high-risk or specified events (see `data/email_notify.example.json`)
- One-click cloud scripts are complete: start (reuse environment / cold start when needed) and stop (remote services + cleanup local tunnel ports)

## Project Layout

- `app/`: FastAPI service, semantic engine, LLM adapters, and session management
- `simulator/`: sensor data simulator (CLI)
- `templates/`: page templates (home, companion, simulator)
- `static/`: frontend scripts and styles
- `scripts/cloud/`: cloud rebuild, one-click start, one-click stop scripts
- `data/`: SQLite database and runtime state
- `docs/`: planning, phase docs, runbooks, and demo notes


## GitHub Branches

- `main`: local workspace code
- `server`: remote server code (pushed separately; no model files)

Model weights are not committed. The cloud scripts download models using `MODEL_NAME` in
`scripts/cloud/launch_openbayes_config.py`.

## Quick Start (Local)

### 1) Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2) Start the service

```bash
uvicorn app.main:app --reload
```

Default URL: `http://127.0.0.1:8000`

### 3) Open the pages

- Dashboard: `http://127.0.0.1:8000/`
- Companion: `http://127.0.0.1:8000/companion`
- Simulator: `http://127.0.0.1:8000/simulator-visualization`

### 4) Generate data (two options)

- Inject from the page: inject directly on `/simulator-visualization`
- CLI simulator:

```bash
python3 simulator/run_simulator.py --profile resting --anomaly none --interval 1.0
```

Interactive mode:

```bash
python3 simulator/run_simulator.py --interactive
```

Supported commands: `profile ...`, `anomaly ...`, `status`, `help`, `quit`

## Model Provider Configuration

Controlled via environment variables (see `app/config.py`):

- `LLM_PROVIDER=mock`: no external model required; good for demos and integration testing
- `LLM_PROVIDER=ollama`: local Ollama (default)
- `LLM_PROVIDER=openai_compatible`: any backend compatible with OpenAI Chat Completions (e.g., vLLM OpenAI API)

Common debugging endpoints:

- `GET /api/llm/health`
- `GET /api/llm/protocol`
- `GET /api/llm/preview`
- `POST /api/llm/generate`

### Default model and local Ollama

- Cloud / `openai_compatible`: `LLM_MODEL_NAME` defaults to **`BioMistral-7B`** (should match vLLM `--served-model-name`).
- If you use **`LLM_PROVIDER=ollama`**, install a local model tag that matches `LLM_MODEL_NAME` (e.g., `ollama pull ...` for a biomedical 7B model, then set `LLM_MODEL_NAME` to the local tag), or use the `mock` provider / the cloud vLLM path.

### Email alerts (sent locally)

1. Copy `data/email_notify.example.json` to **`data/email_notify.json`** (this file is in `.gitignore`; do not commit secrets).
2. Fill in SMTP host/port, `smtp_username` / `smtp_password`, sender `from_address`, recipient list `to_addresses`, etc.; set **`enabled`** to `true`.
3. Common setups: `587` + `use_tls: true`; or `465` + `use_ssl: true` and `use_tls: false`.
4. Tune triggers in JSON: `alert_on_risk_levels`, `alert_on_event_labels`, `cooldown_seconds` (default 300 seconds; avoids spamming).

Environment variable **`EMAIL_NOTIFY_CONFIG_PATH`** can point to another config file path.

## Cloud Run (OpenBayes)

### One-click start (run locally; connects to remote)

```bash
python3 scripts/cloud/launch_openbayes.py
```

This script automatically:

- connects to the remote host via SSH
- syncs the project to the remote persistent directory
- checks whether the remote environment can be reused (`.venv` + model)
- performs a cold start when needed (create env, install deps, download model, write `.env`)
- starts/restarts `vLLM` and FastAPI
- creates a local tunnel (default `18000 -> 8000`)

**Single source of truth**: SSH host, paths, model, ports, timeouts, etc. are configured in **`scripts/cloud/launch_openbayes_config.py`**. `launch_openbayes.py` / `stop_openbayes.py` read it and `export` the corresponding env vars on the remote host for `remote_bootstrap` and `start/stop_openbayes_services.sh`.
(Local `app/config.py` and email `data/email_notify.json` are managed separately.)

Common flags:

```bash
python3 scripts/cloud/launch_openbayes.py --check-only
python3 scripts/cloud/launch_openbayes.py --skip-sync
python3 scripts/cloud/launch_openbayes.py --no-browser
```

Convenience wrappers:

- macOS / Linux: `scripts/cloud/launch_openbayes.command`
- Windows: `scripts/cloud/launch_openbayes.bat`

### Remote persistence and fast restarts (recommended)

**Goal**: from the second run onwards, prefer "start processes" over reinstalling dependencies or re-downloading models.

1. **Put heavy assets on the persistent disk** (the scripts default to **`/openbayes/home`**)
   - Project: `REMOTE_PROJECT_ROOT` (includes `.venv`, `.env`, `data/`)
   - Model: `REMOTE_MODEL_DIR` (contains `config.json` and weight shards)
   - Cache: `/openbayes/home/cache` (pip / HuggingFace / ModelScope; used by bootstrap)
   Do not put models or `.venv` under volatile paths such as `/root`. If the platform only guarantees persistence for `/openbayes/home`, other paths may be wiped after restarts.

2. **Fast path in one-click start** (already implemented)
   If the remote host has **both** `PROJECT_ROOT/.venv/bin/python` and `MODEL_DIR/config.json`, the script will **not** rerun `remote_bootstrap_openbayes.sh` (no repeated `pip install`, no repeated model download). It only runs `stop_openbayes_services.sh` + `start_openbayes_services.sh`.
   A long `[remote] Still running...` is usually the first cold start (model download) or a persistence issue that makes every run look like a fresh machine.

3. **Daily shutdown**
   Use **`stop_openbayes.py`** to stop vLLM/FastAPI while keeping the environment and model on disk. Avoid "delete container / replace machine" unless you confirm the new instance mounts the same persistent volume.

4. **Faster starts when code has not changed**
   Use **`--skip-sync`** to skip local upload + remote extraction; the script will only check the environment and start services.

5. **Platform checks**
   In the OpenBayes (or similar) console, verify that the workspace/data disk matches the `OPENBAYES_HOME` used by the script. Even if instances move across nodes, the fast path still works as long as the persistent volume is mounted at the same directory.

6. **Snapshots / restore**
   If a snapshot includes the persistent `.venv` and the full model directory, restoring usually enables **fast start** (you still need vLLM to load the model, but you do not need to download it again). See **`docs/cloud/low_cost_and_shutdown_strategy.md`** for "Snapshot save and restore".

### One-click stop (remote services + local tunnel)

```bash
python3 scripts/cloud/stop_openbayes.py
```

Common flags:

```bash
python3 scripts/cloud/stop_openbayes.py --remote-only
python3 scripts/cloud/stop_openbayes.py --local-only
python3 scripts/cloud/stop_openbayes.py --kill-local-http
```

Convenience wrappers:

- macOS / Linux: `scripts/cloud/stop_openbayes.command`
- Windows: `scripts/cloud/stop_openbayes.bat`

## Cloud Script FAQ (current implementation)

1. **Can I start from an empty server with one click?**
Yes. If the remote environment cannot be reused, the script automatically runs `scripts/cloud/remote_bootstrap_openbayes.sh` to initialize the environment, download the model, and start services.

2. **Is SSH access sufficient?**
The connection layer is plain SSH, but the remote host must meet the runtime prerequisites: Linux + Bash, `python3`/`pip`, access to dependency/model sources, and enough resources to run `vLLM`. The default directory convention is `/openbayes/home/...` (configurable).

3. **Why is it still slow every time?**
The common cause is **missing persistence or a fresh disk each time**: models and `.venv` are not under `/openbayes/home`, or the persistent disk is empty after instance rebuild. Then the script repeatedly takes the cold-start path. Follow the checks in "Remote persistence and fast restarts".

4. **If I must stop to save money and volatile directories are lost, what can I do?**
See **`docs/cloud/low_cost_and_shutdown_strategy.md`** (external model backup, local development, smaller models, confirming whether the platform keeps the workspace, etc.).

## Remote rebuild (restore after cleanup)

If the remote temporary directory is wiped, you can run:

```bash
bash scripts/cloud/rebuild_openbayes.sh
```

This script:

1. Generates **`ssh_command`** at the project root based on **`scripts/cloud/launch_openbayes_config.py`** (for `sshpass`; it is in `.gitignore`; do not commit it)
2. Uses **`REMOTE_PROJECT_ROOT`** from config as the remote extraction target (same as one-click start)
3. Syncs the project and runs remote **`remote_bootstrap_openbayes.sh`**

The printed **SSH tunnel command** uses the same local/remote ports as `LOCAL_FORWARD_PORT` and `REMOTE_HTTP_PORT` in `launch_openbayes_config.py`.

## Documentation Index

- New machine / new environment: `docs/new_environment_setup_guide.md`
- End-to-end technical overview: `docs/end_to_end_technical_overview.md`
- Demo recording script: `docs/demo_recording_script.md`
- Planning and phase docs: `docs/planning/`, `docs/phase1/`, `docs/phase2/`, `docs/phase3/`
