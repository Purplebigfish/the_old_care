**Development Memo: Step-by-Step Implementation Plan for the Elderly Emotional Companion System**

**1. Project Objective**
To complete a prototype system within 6 weeks that is demonstrable, suitable for academic papers, and capable of gradual expansion. The goal is to establish a complete pipeline:
`Wearable/Simulator -> Data Reception Service -> Semantic Translation Layer -> Large Language Model (LLM) -> Frontend Interface/Voice Announcement`

The primary objective of this project is not to create a complex product from the outset, but to first build a stable Minimum Viable Product (MVP), then incrementally enhance it.

**2. MVP Definition**
The first version of the system is only required to achieve the following capabilities:
*   Receive real-time sensor data, which can originate from an actual wearable device or a simulator.
*   Identify at least 3 states: `Normal`, `Sedentary`, `Fall_Detected`.
*   Convert these states into structured semantic tags.
*   Automatically invoke a large language model to generate a single piece of companion dialogue.
*   Display real-time data, current state, and the model's response on a webpage.

Once these 5 points are successfully implemented, the system will already possess demonstration value and provide a foundation for a paper.

**3. Recommended Technical Stack**

**3.1 Backend**
*   **Language:** `Python`
*   **Web Framework:** `FastAPI`
*   **Real-time Communication:** `WebSocket` or `TCP/UDP`
*   **Data Processing:** `NumPy`, `Pandas`
*   **Storage:** `SQLite`

**3.2 Frontend**
*   **When time is tight:** `FastAPI + Jinja2 + ECharts`
*   **For better interaction later:** `React`

**3.3 Large Language Model (LLM)**
*   **Priority for Development Phase:** `DeepSeek API` or `OpenAI API`
*   **Local Deployment Candidates:** `Qwen2.5-7B-Instruct`, `Llama 3.1 8B Instruct`
*   **Recommended Strategy:** Use a cloud-based API first to establish the workflow. Later, add a local model version for thesis defense and academic discussion.

**3.4 Voice Capabilities**
*   **Text-to-Speech (TTS) Priority:** `Edge TTS`
*   **Automatic Speech Recognition (ASR):** Not the main focus; can be added later.

**4. General Development Principles**
*   Prioritize "making it work" before "making it smarter."
*   Risk assessment should be handled by a rule engine; the LLM is only responsible for generating expressive output.
*   Log all inputs and outputs for debugging, replay, and paper writing.
*   Preserve a demonstrable version after completing each stage; do not start over.

**5. Phased Execution Plan**

**Phase One: Establishing the Data Pipeline**
*   **Objective:** Enable the computer to stably receive real-time data from the wearable or simulator, and display and store it.
*   **Tasks for This Phase:**
    *   Design a unified data protocol.
    *   Write a simulator to generate data for various test scenarios.
    *   Write a data reception service.
    *   Implement data storage.
    *   Implement real-time visualization.

*   **Recommended Data Format:**
    ```json
    {
      "device_id": "band_001",
      "timestamp": 1700000000,
      "acc_x": 0.12,
      "acc_y": -0.03,
      "acc_z": 9.78,
      "gyro_x": 0.01,
      "gyro_y": -0.05,
      "gyro_z": 0.02,
      "heart_rate": 74,
      "spo2": 98,
      "battery": 82,
      "source": "simulator"
    }
    ```

*   **What to Do First:**
    *   **Step 1: Define Fields and Data Protocol**
        *   **To Complete:** Specify the fields for each message, define the timestamp format, and decide on the communication method (`UDP`, `TCP`, or `WebSocket`).
        *   **Acceptance Criteria:** Produce a fixed protocol document that all subsequent modules will follow.
    *   **Step 2: Write the Simulator**
        *   **To Complete:** Simulate normal sitting data, slow walking data, vigorous shaking data, data for a fall followed by stillness, and data with elevated heart rate but minimal movement.
        *   **Acceptance Criteria:** Ability to switch scenarios via command line, continuously send data, and specify the sending frequency.
    *   **Step 3: Write the Data Reception Service**
        *   **To Complete:** Have the server receive sensor messages, perform basic validation on invalid data, and write valid data to the database.
        *   **Acceptance Criteria:** Able to receive data continuously for at least 10 minutes without significant packet loss; server logs are viewable.
    *   **Step 4: Implement a Real-time Monitoring Page**
        *   **To Complete:** Display acceleration curves, heart rate curves, the most recent raw data, and indicate whether the data source is the wearable or the simulator.
        *   **Acceptance Criteria:** The page refreshes in real-time and allows intuitive observation of data changes.

*   **Output of This Phase:**
    *   A stable data reception pipeline.
    *   A simulator script.
    *   A real-time monitoring page.
    *   A log of raw data.

**Phase Two: Building the Semantic Translation Layer**
*   **Objective:** Convert raw numerical data into interpretable state labels to provide context for the subsequent LLM.
*   **Tasks for This Phase:**
    *   Design logic for sliding window feature extraction.
    *   Write a rule engine.
    *   Output a structured state object.
    *   Establish state logging and replay testing.

*   **Recommended Features:**
    *   Mean of resultant acceleration
    *   Acceleration peak value
    *   Acceleration variance
    *   Posture change magnitude
    *   Duration of stillness
    *   Mean heart rate
    *   Heart rate change rate

*   **Recommended State Labels:**
    *   `Normal`
    *   `Walking`
    *   `Sedentary`
    *   `High_Stress`
    *   `Fall_Detected`

*   **What to Do First:**
    *   **Step 1: Implement Sliding Window Feature Extraction**
        *   **To Complete:** Extract features every 3 to 5 seconds, perform window aggregation on continuous data, and output results in a unified format.
        *   **Acceptance Criteria:** Any segment of raw data can be converted into a set of features; the feature results can be logged.
    *   **Step 2: Implement the First Version of the Rule Engine**
        *   **To Complete:** Use threshold methods to identify `Sedentary` and `Fall_Detected`; output `Normal` for cases that cannot be matched.
        *   **Suggestion:** Do not use machine learning yet. Focus on ensuring the rules are explainable, debuggable, and presentable.
        *   **Acceptance Criteria:** Simulation scenarios can trigger the corresponding labels with a controllable number of false positives.
    *   **Step 3: Incorporate Individualized Baselines**
        *   **To Complete:** Calculate the user's resting heart rate baseline, adjust high-stress thresholds based on the personal baseline, and set different sedentary reminder strategies for different times of day.
        *   **Acceptance Criteria:** Thresholds are not completely hard-coded; the system demonstrates "personalization."
    *   **Step 4: Output a Structured State Object**
        *   **Recommended Output Format:**
            ```json
            {
              "event": "none",
              "activity": "sedentary",
              "risk_level": "low",
              "confidence": 0.82,
              "duration_minutes": 185,
              "heart_rate_status": "normal",
              "prompt_trigger": true
            }
            ```
        *   **Acceptance Criteria:** The subsequent Prompt module can directly consume this object; the frontend can directly display these fields.

*   **Output of This Phase:**
    *   A semantic translation module.
    *   State recognition logs.
    *   Several test cases and parameter tuning records.

**Phase Three: Integrating the Large Language Model (LLM)**
*   **Objective:** Enable the system to autonomously generate natural, kind, and non-medicalized companion dialogue based on the semantic state.
*   **Tasks for This Phase:**
    *   Select and integrate an LLM API.
    *   Design a Prompt template.
    *   Implement an automatic triggering mechanism.
    *   Control the reply frequency to avoid excessive disturbance.

*   **Recommended Model Selection Strategy:**
    *   **For Development and Debugging:** Prioritize `DeepSeek API` or `OpenAI API`. Reasons: Stable response, fast prompt iteration, more natural generation tone.
    *   **For Later Local Deployment:** Prioritize `Qwen2.5-7B-Instruct` or `Llama 3.1 8B Instruct`. Reasons: Sufficient capability for the project's short-text companion tasks, mature deployment, supports the academic argument of "local privacy-friendly."

*   **Recommended Hierarchical Prompt Design:**
    *   Split the prompt into four layers: `system prompt`, `user profile`, `sensor context`, `task instruction`.

*   **Example Prompt Structure:**
    ```
    Role: You are the user's intelligent nursing companion assistant, with a gentle, natural, and familiar tone like a younger family member.
    Safety Rules:
    - Do not make medical diagnoses
    - Do not cause panic
    - For high-risk situations, prioritize suggesting contacting family or medical staff
    User Profile:
    - Name: Uncle Zhang
    - Age Group: Elderly
    - Preference: Does not like overly commanding expressions
    Sensor Context:
    - Event: None
    - Activity: Sedentary
    - Duration: 180 minutes
    - Heart Rate Status: Normal
    - Time: 4 PM
    Task:
    Please generate a brief, natural, and caring proactive reminder, suggesting the user get up and move around.
    ```

*   **What to Do First:**
    *   **Step 1: Encapsulate a Unified LLM Calling Interface**
        *   **To Complete:** Hide the differences between various model APIs and define a unified input/output format.
        *   **Acceptance Criteria:** Business logic does not need to be changed when switching models.
    *   **Step 2: Implement the Prompt Assembler**
        *   **To Complete:** Extract fields from the state object and automatically populate them into the Prompt template.
        *   **Acceptance Criteria:** Different states can generate different Prompts.
    *   **Step 3: Implement the Triggering Mechanism**
        *   **To Complete:** Trigger only when the state changes; set a cooldown period (e.g., no repeated reminders within 10 minutes).
        *   **Acceptance Criteria:** Avoids spamming replies every second due to prolonged sedentary behavior.
    *   **Step 4: Constrain Model Output Format**
        *   **Suggestion:** Have the model output JSON:
            ```json
            {
              "reply_text": "Uncle Zhang, you've been sitting for quite a while. How about getting up and moving around slowly for two minutes?",
              "tone": "gentle",
              "intent": "encourage_movement",
              "tts_priority": "normal"
            }
            ```
        *   **Acceptance Criteria:** The frontend and voice module can use it directly; inputs and outputs are clearly recorded in the logs.

*   **Output of This Phase:**
    *   A callable model interface.
    *   A Prompt assembler.
    *   Automated companion dialogue capability.

**Phase Four: Frontend and Interaction Refinement**
*   **Objective:** Equip the system with complete demonstration capabilities, suitable for course presentations and recording for academic papers.
*   **Page Suggestions:**
    *   **Page 1: Companion Page**
        *   Display: Current state, current risk level, the most recent model reply, manual trigger button, announcement button.
    *   **Page 2: Backend Monitoring Page**
        *   Display: Real-time heart rate chart, real-time motion chart, current event label, recent logs, current model status.

*   **What to Do First:**
    *   **Step 1: Implement the Status Panel**
        *   **To Complete:** Real-time display of the current state label, current event, and risk level.
    *   **Step 2: Implement the Conversation Display Area**
        *   **To Complete:** Display the most recent model reply and record historical replies.
    *   **Step 3: Implement the Backend Monitoring Page**
        *   **To Complete:** Display real-time charts and system logs.

*   **Output of This Phase:**
    *   A frontend interface suitable for demonstrations.
    *   A backend monitoring page suitable for debugging.

**Phase Five: Voice and Local Model Enhancement**
*   **Objective:** Add impressive features without compromising the stability of the core system.
*   **Priority Recommendations:**
    *   Priority 1: TTS Voice Announcement
    *   Priority 2: Local Model Deployment
    *   Priority 3: ASR Voice Input

*   **What to Do First:**
    *   **Option A: Implement TTS First**
        *   **Suitable When:** Need to enhance presentation effect and time is limited.
        *   **To Complete:** Convert `reply_text` into speech, support click-to-play, and enable automatic playback for high-priority replies.
    *   **Option B: Implement Local Model**
        *   **Suitable When:** Need to emphasize privacy protection or discuss edge deployment in the paper.
        *   **To Complete:** Deploy a local model using `Ollama` or a similar solution, connect the unified LLM interface to the local model, and compare the performance difference between local and cloud models.

*   **Output of This Phase:**
    *   Voice announcement capability, or a locally deployed model version.

**Phase Six: Paper and Presentation Material Compilation**
*   **Objective:** Form complete, submittable, and defensible materials.
*   **Required Tasks:**
    *   Record a demonstration video.
    *   Organize system architecture diagrams.
    *   Draw semantic translation flowcharts.
    *   Export experimental logs and charts.
    *   Write a system comparative analysis.
*   **Suggested Demonstration Scenarios:**
    *   **Scenario A: Fall Detection Process:** Simulate or trigger a fall, the system identifies `Fall_Detected`, the page displays a high-risk event, and the system broadcasts a caring and assistance suggestion.
    *   **Scenario B: Sedentary Reminder Process:** Simulate prolonged sitting, the system identifies `Sedentary`, and the model autonomously generates a gentle reminder.
    *   **Scenario C: High-Stress Soothing Process:** Simulate high heart rate with low activity, the system identifies a tense state, and the model generates a soothing message.
*   **Output of This Phase:**
    *   A demonstration video.
    *   Technical documentation.
    *   Charts and descriptions needed for the paper.

**6. Six-Week Task Schedule**
*   **Week 1:** Finalize data protocol, write simulator, write reception service, set up database, create real-time charts.
*   **Week 2:** Perform feature extraction, build rule engine, implement `Normal`, `Sedentary`, `Fall_Detected`, create state logs.
*   **Week 3:** Integrate LLM API, write Prompt templates, implement automatic triggering, record model inputs and outputs.
*   **Week 4:** Add user profiles, incorporate individualized baselines, optimize reminder strategies, refine safety rules.
*   **Week 5:** Choose one: Implement TTS or local model, perfect frontend display, record a rehearsal video.
*   **Week 6:** Compile paper materials, supplement charts, complete the final demo for defense.

**7. Development Sequence Reminder**
Subsequent development must follow this sequence; do not skip steps:
1.  First, complete the simulator and data reception.
2.  Then, complete state identification.
3.  Next, integrate the large model.
4.  Then, optimize the frontend.
5.  Finally, add voice and local deployment.

Do not invest significant time in Prompt engineering, UI beautification, or complex model deployment until the foundational pipeline is established.

**8. Immediate First Steps**
Start now by:
1.  Creating the project directory structure.
2.  Writing the data protocol specification.
3.  Implementing a sensor data simulator.
4.  Implementing the simplest possible data reception service.
5.  Viewing the real-time received data in a browser.

Only after completing these 5 tasks should you proceed to the next phase.

**9. Subsequent Development Advice**
After completing each module, always add three things:
*   A brief documentation note.
*   A set of test cases.
*   A short video, screenshot, or demonstrable artifact.

This ensures you won't have to redo work later when preparing your paper and defense.