# Charts and Screenshots Checklist

## 1. Web page screenshots

### 1. Dashboard overview

Recommended content to show:

- real-time vital sign charts
- latest raw data packet
- latest semantic state
- risk level

Suggested screenshot states:

- normal resting state
- fever or high heart-rate state
- high-risk fall state

Paper usage:

- show the monitoring UI
- demonstrate that raw data and semantic inference are connected end-to-end

### 2. Simulator Injection Console

Recommended content to show:

- Full Manual Tuning section
- full set of sliders
- scenario preset buttons
- current preview packet

Suggested screenshot states:

- full manual tuning view (complete)
- after selecting a preset
- after saving a custom preset

Paper usage:

- show scenario reproduction and manual control capability
- highlight suitability for teaching, debugging, and experiment reproduction

### 3. Companion Conversation page

Recommended content to show:

- current status panel
- proactive reminder messages
- user replies
- policy configuration panel

Suggested screenshot states:

- everyday companion chat
- a proactive reminder trigger
- after adjusting the proactive reminder policy

Paper usage:

- show that semantic states drive LLM interaction
- demonstrate elderly-friendly companion interaction design

## 2. System figures

### 1. Overall system architecture diagram

Suggested modules:

- data simulator
- FastAPI backend
- SQLite storage
- semantic translation layer
- LLM adapter layer
- dashboard page
- companion page
- simulator page
- cloud model service

### 2. Data flow diagram

Suggested pipeline:

`simulator raw data -> ingestion -> database storage -> sliding-window feature extraction -> rule engine -> semantic state -> prompt assembly -> LLM -> proactive reminders / chat replies -> frontend display`

### 3. Semantic translation layer flow

Key points to emphasize:

- raw sensor data is not sent directly to the LLM
- window statistics and state abstraction happen first
- then a structured state object is produced

### 4. Proactive reminder flow

Key points to emphasize:

- state-change detection
- risk-level checks
- cooldown mechanism
- remind later
- mark-as-read handling

### 5. Model adapter layer structure

Key points to emphasize:

- Prompt Builder
- unified Adapter interface
- OpenAI-compatible implementation
- Ollama-compatible implementation
- upper-layer business logic does not depend on a specific model

## 3. Scenario illustrations

### 1. Fall detection scenario

Sequence:

1. Click `Fall Event` in the simulator
2. Show high acceleration and high angular velocity
3. Semantic layer classifies it as high risk
4. Companion page generates a proactive check-in

### 2. Fever scenario

Sequence:

1. Click `Fever` in the simulator
2. Show elevated temperature and higher heart rate
3. Semantic layer identifies `high_temperature`
4. Model generates a gentle reminder

### 3. Anxiety scenario

Sequence:

1. Click `Anxiety` in the simulator
2. Show high heart rate with low motion
3. Semantic layer classifies a warning state
4. Companion page responds with a calming reply

### 4. Sedentary scenario

Sequence:

1. Simulate a long period of low activity
2. Trigger `sedentary`
3. Apply cooldown and trigger policy
4. Generate a proactive movement reminder

## 4. Figure preparation tips

- Use a consistent dark style for architecture/flow diagrams to match the UI theme.
- Use a consistent browser window size for screenshots to avoid large size variations in the paper.
- Add a one-line caption for each figure, for example:
  - Figure 1: Overall system architecture
  - Figure 2: Processing pipeline from raw data to semantic states
  - Figure 3: Simulator full manual tuning interface
  - Figure 4: Proactive companion interaction in a fall scenario
