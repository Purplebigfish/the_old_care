# Running This Project on a New Machine: Command & Script Order

This document explains the recommended command order to get the project running on a machine that has **never set up** this repository before. For a deeper architecture overview, see `docs/end_to_end_technical_overview.md`.

---

## 1. Prerequisites

1. Install **Python 3** (3.10+ recommended; any version that can run FastAPI is fine).
2. Ensure your terminal can run `python3` (on Windows this may be `py -3` or `python`).

---

## 2. Run Locally (recommended first)

### 2.1 Enter the project directory

```bash
cd /path/to/project_root
```

Replace `/path/to/project_root` with the actual path on your machine.

### 2.2 Create and activate a virtual environment

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell or CMD):**

```text
python -m venv .venv
.venv\Scripts\activate
```

### 2.3 Install dependencies

```bash
pip install -r requirements.txt
```

### 2.4 (Optional) Use the mock model if Ollama is not installed

The default configuration is `LLM_PROVIDER=ollama`. If Ollama is not installed or not running, the companion/LLM endpoints will not be able to reach the model backend. You can start with the built-in mock provider:

**macOS / Linux:**

```bash
export LLM_PROVIDER=mock
```

**Windows (current terminal session):**

```text
set LLM_PROVIDER=mock
```

### 2.5 Start the web service

```bash
uvicorn app.main:app --reload
```

Keep this terminal running. The app initializes the database at startup; you typically **do not** need to run a separate initialization script.

Default URL: **http://127.0.0.1:8000**

### 2.6 Open pages in your browser

| URL | Description |
|------|------|
| http://127.0.0.1:8000/ | Real-time monitoring dashboard |
| http://127.0.0.1:8000/companion | Companion chat |
| http://127.0.0.1:8000/simulator-visualization | Simulator visualization console |

### 2.7 (Optional) Inject sensor data

Open another terminal, `cd` into the project root, activate `.venv`, and choose one:

**CLI simulator** (POSTs to local port 8000 at a fixed interval):

```bash
python3 simulator/run_simulator.py --profile resting --anomaly none --interval 1.0
```

**Interactive mode** (switch `profile` / `anomaly` at runtime):

```bash
python3 simulator/run_simulator.py --interactive
```

You can also inject data directly from the **simulator visualization page** without running `run_simulator.py`.

---

## 3. Use a real model via Ollama (local)

On top of section 2:

1. Install and start **Ollama**.
2. Pull a model tag that matches your configuration (see `LLM_MODEL_NAME` in `app/config.py`. The default **`BioMistral-7B`** is intended for cloud vLLM/OpenAI-compatible backends; for Ollama, set it to an actual local tag from `ollama list`).
3. Set environment variables (omit if they already match defaults):

```bash
export LLM_PROVIDER=ollama
export OLLAMA_BASE_URL=http://127.0.0.1:11434
```

4. Run:

```bash
uvicorn app.main:app --reload
```

---

## 4. Connect to OpenBayes (cloud)

Use this if you already have a workspace/container on OpenBayes and want to sync from your machine and access the remote service via a one-click script.

**If you only connect to the cloud and do not run FastAPI locally:** as long as you have **Python 3** and **a local copy of this repository** (clone/copy is fine for syncing), you can start from this section and **skip** the `venv`, `pip install -r requirements.txt`, and `uvicorn` steps in section 2. Your browser will access the **cloud** service via the local tunnel. If `paramiko` is missing, the one-click script may run `pip install --user paramiko` automatically.

1. Install **Python 3** locally (to run scripts; the one-click scripts may install `paramiko`, etc.).
2. Edit **`scripts/cloud/launch_openbayes_config.py`** (SSH host/port/password, remote paths, local forward port, etc.).
3. Run in the project root:

```bash
python3 scripts/cloud/launch_openbayes.py
```

This script connects to the remote host, syncs the project, checks/starts remote vLLM and FastAPI, and creates a local tunnel to the remote web service.

4. Open the local forwarded URL in your browser (commonly **http://127.0.0.1:18000** by default; follow your config).

When you finish, run one-click stop to stop remote services and free local tunnel ports:

```bash
python3 scripts/cloud/stop_openbayes.py
```

**Note:** If the cloud environment is wiped and you need to rebuild the persistent directory and dependencies from scratch, you can use `bash scripts/cloud/rebuild_openbayes.sh` (requires SSH config per that script). This is not required for typical local development on every new machine.

**Convenience wrappers:**

- Start: macOS/Linux `scripts/cloud/launch_openbayes.command`, Windows `scripts/cloud/launch_openbayes.bat`
- Stop: macOS/Linux `scripts/cloud/stop_openbayes.command`, Windows `scripts/cloud/stop_openbayes.bat`

---

## 5. Quick checklist (minimal local run)

| Step | Command / action |
|------|------------|
| 1 | `cd` into the repo root |
| 2 | `python3 -m venv .venv` → `source .venv/bin/activate` (Windows: `.venv\Scripts\activate`) |
| 3 | `pip install -r requirements.txt` |
| 4 | (No Ollama) `export LLM_PROVIDER=mock` |
| 5 | `uvicorn app.main:app --reload` |
| 6 | Open http://127.0.0.1:8000 and related paths in a browser |
| 7 | (Optional) run `python3 simulator/run_simulator.py ...` in another terminal, or inject data from the page |

Steps 1–6 are sufficient to run the project on a new machine. Step 7 helps continuously generate sensor data so charts and semantic states change over time.

---

## 6. Related docs

- Root **README.md**: feature overview and cloud one-click start/stop summary.
- `docs/end_to_end_technical_overview.md`: detailed data flow, API, prompt, and frontend behavior.
