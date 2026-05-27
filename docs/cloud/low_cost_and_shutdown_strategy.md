# Low-cost Operation and Data Retention After Shutdown (OpenBayes / Similar Platforms)

## First, distinguish two scenarios

1. **"Shutdown / stop"**: the instance is paused/stopped, but the **workspace disk still exists** (common case: the persistent directory remains).
   - As long as the **project, `.venv`, model, and caches** are all under **`/openbayes/home`**, the next start should take the **fast path** (no re-download of the model, no full dependency reinstall). Only the "start processes" step may still take some time.

2. **"Destroy / replace instance / non-persistent disk wiped"**: directories outside **`/openbayes/home` (or the platform's promised persistent volume)** are lost, **or** even the persistent volume is reclaimed.
   - This is a **product/plan policy** issue. Application code alone cannot magically retain data stored in non-persistent paths.

---

## Snapshots and restore: can you "start quickly"?

It depends on whether the snapshot **includes** the same persistent data required by this repo's "fast path":

| Snapshot contents | Typical behavior when you run `launch_openbayes.py` after restore |
|----------|---------------------------------------------|
| **Includes** the project under `/openbayes/home` (with `.venv`), `MODEL_DIR` (with `config.json` and weights), and caches | **Fast**: the script takes the "stop + start only" path, does not run full `remote_bootstrap`, and does not re-download the model. The main cost is **vLLM loading weights into GPU memory** (usually much shorter than downloading everything). |
| **Only includes the OS/system disk image**, not the persistent volume above | **Slow**: equivalent to a cold start; it will reinstall dependencies and download the model again (especially if there is no cache). |
| **Image preinstalls dependencies but the model still needs to be pulled** (e.g., from object storage) | **Medium**: skips some pip steps but still needs to download the model. |

Conclusion: snapshots are **useful and significantly faster** only when, after restore, the directories under **`OPENBAYES_HOME` are identical to before shutdown**. Check the OpenBayes documentation to confirm whether "snapshots include the workspace data disk". If you only snapshot the OS layer, you still need the workarounds below.

The workarounds below are mainly for cases where you **must shut down to save money** or where **each instance behaves like a fresh machine**.

---

## Workarounds (recommended order)

### A. Pin everything "heavy" under the persistent root (lowest cost, do this first)

The scripts already default to:

- Project: `/openbayes/home/elderly-companion` (includes `.venv`, `.env`)
- Model: `/openbayes/home/models/...`
- Cache: `/openbayes/home/cache`

Do **not** install the model or virtual environment under `/root`, `/tmp`, etc.
If things are still "slow every time", first verify in the console: **is the persistent directory mounted for the current workspace the same as the script's `OPENBAYES_HOME`**, and does "shutdown" actually imply disk deletion for your plan?

### B. Develop locally; use the cloud only for demos (most cost-effective and stable)

- Daily: run `uvicorn` with `LLM_PROVIDER=mock` or local **Ollama** (use a smaller model if you have no GPU).
- Defense/demo: start OpenBayes and use one-click start. After the demo, run **`stop_openbayes.py`** to stop services, and **reuse the same workspace** if possible to enable fast restarts next time.

### C. External model backup: store large files in cheap storage and restore into the persistent disk on startup

If the platform only wipes non-persistent disks, **models on the persistent disk remain**. If the persistent disk can also be wiped or you frequently switch workspaces, you can:

1. After the **first successful download**, archive the entire **`MODEL_DIR`** and upload it to:
   - your own object storage (OSS / COS / S3, etc.), a direct-download cloud drive link, or any HTTPS URL you control (mind access permissions).
2. On the next new instance or empty disk: **first** download and extract the archive to **`/openbayes/home/models/<your-model-dir>`**, then run one-click start.
   This skips the long pull from HuggingFace/ModelScope (you may still need to create `.venv`, which is much smaller than the model).

> This repo does not currently include a universal switch to "download model bundles from a URL". If needed, you can run a `curl | tar` command on the remote host, or put this step in a private script. Protect URLs and tokens; never commit secrets to a public repo.

### D. Use a smaller model for demos

If every run is a cold start and you must download models from the internet, switching to a **smaller** checkpoint can greatly reduce wait time (update `MODEL_NAME` and `REMOTE_MODEL_DIR` in `launch_openbayes_config.py` / env vars, and confirm vLLM can load it). Smaller models are often sufficient for demos.

### E. Use mock only: run the web + semantic pipeline in the cloud without a large model

If the demo does not require real-time LLM responses, set remote `.env` to `LLM_PROVIDER=mock` so you **do not need to run vLLM**. This reduces GPU usage and image size. (You need to adjust the remote bootstrap/start strategy yourself; the current cloud default is `openai_compatible` + vLLM.)

---

## Platform capabilities to confirm (follow official docs/support)

Plans differ significantly; verify in the console/docs:

- Whether the **workspace/data disk** is retained after "shutdown/stop billing"; and whether the retained path is `/openbayes/home`.
- Whether the platform provides **image snapshots, environment export, workspace cloning** for fast restoration.
- Whether **idle auto-shutdown** also implies **data retention** (some platforms keep disks on shutdown; others reclaim disks when releasing instances).

These are **platform capabilities**. This repo only guarantees that **everything intended to persist lives under `OPENBAYES_HOME`**, consistent with the fast-path logic in `launch_openbayes.py`.

---

## How this maps to the repo scripts

- **Fast path** (skips full `remote_bootstrap`): remote host already has **`PROJECT_ROOT/.venv/bin/python`** and **`MODEL_DIR/config.json`**.
- **Skip sync time**: add **`--skip-sync`** when starting locally (when code has not changed and the remote project is already present).

If you want to make "download model bundles from your own URL" an optional environment variable and integrate it into `remote_bootstrap_openbayes.sh`, you can add something like `MODEL_BUNDLE_URL` in a future iteration (prefer private buckets/internal networks for safety).
