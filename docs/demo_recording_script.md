# Project Demo Video · Recording Script (Storyboard + Voiceover)

Use this as a recommended **recording order and talking points** for a screen-capture walkthrough of this repo. You can trim segments based on the target duration. A local demo uses **http://127.0.0.1:8000** by default (if using an OpenBayes tunnel, use **http://127.0.0.1:18000**, etc.; below we refer to this as the "site base URL").

---

## Pre-checks (about 2 minutes)

| Item | Notes |
|----|------|
| Service is running | Local `uvicorn` is up, or cloud tunnel is connected; browser can open the home page |
| Model strategy | For stability, set `LLM_PROVIDER=mock`; switch to Ollama / cloud for a real model demo |
| Privacy | Do not expose `launch_openbayes_config.py` passwords or SSH keys; use masking or a dedicated demo account |
| Browser | Fullscreen or fixed 1920×1080 window; hide bookmarks bar and extra extensions |
| Data | Optionally call `POST /api/demo/reset` (from the simulator page or via API) for a clean state before recording |

---

## Intro (optional, 15–30 seconds)

**On screen:** title card or a quick scroll through the repo README / structure.

**Voiceover notes:**

- "This is an elderly-focused emotional companion prototype using **multimodal sensing + a large language model**."
- "Data comes from a **simulated wearable**, goes through a semantic layer, and then drives **companion dialogue**. Real devices can be plugged in using the same protocol."

---

## Scene 1: How to run the project (30–60 seconds)

**On screen:** terminal or `docs/new_environment_setup_guide.md` (no need to read every command line).

**Voiceover notes:**

- "The backend is **FastAPI**; dependencies are in `requirements.txt`. Locally you can run **`uvicorn app.main:app`**."
- "You can use the **mock model**, or switch to **Ollama / cloud vLLM** via the `LLM_PROVIDER` environment variable."

**Optional fast cut:** if you already started the service beforehand, just show the browser tab here to avoid a long dependency-install screen.

---

## Scene 2: Real-time monitoring dashboard (about 1–2 minutes)

**Path:** `site base URL/` (e.g., `http://127.0.0.1:8000/`)

**On screen:** heart rate / SpO2 / blood pressure charts, latest JSON packet, semantic summary, and `reason_codes` chips.

**Voiceover notes:**

- "This is the **phase-1 path**: the simulator sends JSON to **`/api/ingest`**, it gets stored, and a sliding window is maintained."
- "This section is the **semantic translation layer** output: activity, body state, risk level, and confidence."
- "The page updates via **polling**, so you can see charts and semantic states change as data updates."

**Tip:** if charts are static, inject data in the next scene first, then return to the dashboard to show changes.

---

## Scene 3: Simulator and anomaly scenarios (about 2–3 minutes)

**Path:** `site base URL/simulator-visualization`

**On screen:** choose a profile (e.g., resting / walking / sleeping), choose an anomaly (e.g., **fall**, **low_spo2**), then inject once or start auto injection.

**Voiceover notes:**

- "The **simulator** generates baseline vitals from the profile, then overlays anomalies to simulate falls, low oxygen, etc."
- "Injected data and the CLI **`run_simulator.py`** use the same **`SensorPacket`** protocol."
- "Switch to **fall**, inject a few records, and then show how high risk appears in event labels and semantic output."

**Pacing:** spend 10–15 seconds per anomaly—enough for viewers to see `event_label` and risk changes.

---

## Scene 4: Companion page · User message + vitals context (about 2–3 minutes)

**Path:** `site base URL/companion`

**On screen:** semantic summary on the side/center; send a user message; if proactive reminders are enabled, show the trigger status.

**Voiceover notes:**

- "User input goes to **`POST /api/companion/message`**."
- "The backend packs the **latest semantic snapshot** and the user's message into the **same model request** JSON, so the model sees both what the user said and the current physical state."
- "You can also click **check proactive reminders**—rules control the frequency via cooldown, while the model focuses on wording."

**Example demo lines (English, consistent with the current prompt):**

1. "My legs feel a little stiff today."  
2. "I think I need help." (after injecting fall or a high-risk state)

**Tip:** with the mock provider, responses are deterministic—highlight that the adapter is swappable. With a real model, mention that deployment can use Ollama / vLLM.

---

## Scene 5: Technical wrap-up (about 1 minute)

**On screen:** optionally open a section in `docs/end_to_end_technical_overview.md` (structure or architecture diagram).

**Voiceover notes:**

- "The detailed data flow, prompt assembly, and output JSON protocol are documented in the technical overview."
- "For cloud deployment, the repo provides one-click **`launch_openbayes`** scripts for sync and tunnel access."

---

## Scene 6: Outro (10–20 seconds)

**Voiceover:** repo name, doc locations, and a link if it is public.

---

## Suggested durations

| Version | Approx. length |
|------|-----------|
| Short | 5–7 minutes (merge scenes 2 & 3) |
| Standard | 10–15 minutes |
| Full | 18–25 minutes (includes environment setup and cloud tunnel demo) |

---

## Appendix: UI path quick reference

| Content | URL path |
|------|-----------|
| Real-time dashboard | `/` |
| Companion chat | `/companion` |
| Simulator console | `/simulator-visualization` |
| Protocol & debugging (optional mention) | `GET /api/llm/protocol`, `GET /api/llm/preview` |

---

## Appendix: recording tips

1. **Rehearse** the injection sequence once to avoid searching for buttons during recording.
2. After **high-risk scenarios**, use demo reset to avoid a long chat history affecting editing.
3. If your recording environment is noisy, record voiceover later using this storyboard as a script.

Good luck with the recording.
