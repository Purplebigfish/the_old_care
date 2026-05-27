

------

# Project Proposal: Elderly Emotional Companion System Based on Multimodal Sensor Fusion and LLMs

## 1. Project Overview

- **Project name**: Implementation of an Elderly Emotional Companion System Based on Multimodal Sensor Fusion and LLM
- **Core goal**: Use existing wearable hardware (an STM32 wristband) to collect physiological and motion data. Through a **semantic translation layer**, convert cold sensor numbers into natural-language states, and drive an LLM to provide proactive emotional companionship with **empathy** and **context awareness**.
- **Key highlights**:
  1. **Hardware–software integration**: Connect low-level embedded data with an upper-layer generative AI workflow end to end.
  2. **Semantic translation**: Propose a “sensor-to-semantics” mapping method to address the fact that LLMs cannot directly understand raw time-series sensor data.
  3. **Proactive interaction**: The system proactively initiates conversation based on abnormal states (e.g., falls, tachycardia, prolonged inactivity) instead of waiting for user prompts.

------

## 2. System Architecture

This project uses a **three-layer architecture**, with the middle “translation layer” as the key focus.

### Layer 1: Perception Layer - *[Ready]*

- **Hardware**: A self-developed STM32 wristband for elder care.
- **Data sources**:
  - **IMU (6-axis/9-axis)**: acceleration ($a_x, a_y, a_z$) and angular velocity ($\omega_x, \omega_y, \omega_z$) -> used to infer motion states.
  - **PPG / heart-rate sensor**: BPM and SpO2 -> used to infer physiological stress.
  - **Location/environmental data**: indoor positioning or barometer data (optional).
- **Data transport**: Send packets in real time to the host (PC/Raspberry Pi) via UDP/TCP or BLE.

### Layer 2: Translation Layer - *[Core of this build]*

- **Purpose**: A bridge between hardware and AI. It reduces dimensionality and classifies high-frequency raw data into **semantic tags** readable by the LLM.
- **Processing logic (Python implementation)**:
  - **Feature extraction**: compute variance, peaks, and means over sliding windows.
  - **State-machine mapping**:
    - `IF` ($Acc_{total} > Threshold_{fall}$) `AND` (rapid barometric change / posture-angle flip) $\rightarrow$ **[Event: Fall_Detected]**
    - `IF` ($HeartRate > 100$) `AND` ($Motion < Threshold_{still}$) $\rightarrow$ **[State: High_Stress / Anxiety]**
    - `IF` ($Motion < Threshold_{still}$) `FOR` (2 hours) $\rightarrow$ **[State: Sedentary / Inactive]**
    - `ELSE` $\rightarrow$ **[State: Normal]**

### Layer 3: Interaction Layer - *[Core of this build]*

- **Model options**: DeepSeek API, ChatGPT API, or a local Llama 3.

- **Expected goal**: Deploy an open-source LLM locally, connect it with a database and end users, and allow users to chat with the model based on their real-time bodily data—providing both emotional and physiological companionship.

- **Dynamic prompt engine**:
  - The system no longer uses static prompts; instead, it injects the tags produced by the translation layer in real time.
  - **Prompt template example**:

    Plaintext

    ```
    Role: You are Mr. Zhang's intelligent care assistant. Speak warmly, like a family member.
    Current Sensor Data:
    - Event: [None]
    - Physical State: [Sedentary for 3 hours] (the user has been sedentary for 3 hours)
    - Heart Rate: [Normal]
    Context: It is 4:00 PM. The user has not been active for a long time.
    Task: Proactively start a conversation based on the state above. Suggest that the user stand up and walk a bit, without sounding too blunt.
    ```

- **Output**: Generate voice or text responses and deliver them to the user.

------

## 3. Implementation Roadmap

Given a 6-week time window, the following “agile development” flow is recommended:

### Phase 1: End-to-end data pipeline (Week 1–2)

- **Goal**: The PC can receive and interpret wristband data in real time (with simulated wristband input).
- **Tasks**:
  1. Write a host-side receiver script.
  2. Design a data protocol (e.g., JSON): `{"acc_z": 9.8, "hr": 75, "timestamp": 12345}`.
  3. Visualize data: use `matplotlib` to plot acceleration signals in real time and ensure no packet loss.

### Phase 2: Build the semantic translator (Week 3–4)

- **Goal**: Make the computer understand “what is happening now.”
- **Tasks**:
  1. **Fall detection algorithm**: implement a simple threshold-based method (e.g., total acceleration > 3g followed by stillness).
  2. **State classifier**: implement logic that outputs state tags (Running, Sitting, Sleeping, Emergency).
  3. **Prompt assembler**: write functions that fill those tags into predefined string templates.

### Phase 3: LLM integration and system bring-up (Week 5)

- **Goal**: The AI starts speaking.
- **Tasks**:
  1. Deploy an appropriate LLM locally or on a rented server (depending on model capability).
  2. **Integration tests**:
    - *Scenario A*: shake the wristband aggressively (simulate a fall) -> console prints `[Detected: Fall]` -> LLM replies: “Mr. Zhang, are you okay? A fall was detected. Would you like me to contact your family?”
    - *Scenario B*: keep the wristband still -> LLM replies: “It’s a nice day today. You’ve been sitting for a while—would you like to drink some water?”
  3. Tune prompt policies and refine the AI tone so it feels more human and less machine-like.

### Phase 4: Packaging and presentation (Week 6)

- **Goal**: Complete the final assignment/paper.
- **Deliverables**:
  1. **Demo video**: record a demo where wristband actions trigger proactive AI care.
  2. **Technical documentation**: focus on how the semantic translation layer turns $9.8m/s^2$ into a “user fell” inference.
  3. **Comparative analysis**: emphasize that compared with traditional wristbands (alarms only), this system provides **emotional soothing** and follow-up suggestions.

------

## 4. Expected Outcome

Submit an **IoT + AI prototype system with a complete end-to-end data flow**.

- **Academic value**: Demonstrate how multimodal data improves LLM usability in a specific vertical domain (elderly care).
- **Engineering value**: Validate full-stack integration from embedded edge devices to cloud/local model services.

Delivery scope includes:

1. A codebase that: simulates IoT wristband reporting; receives and processes data on a local (or cloud) server; runs an LLM locally connected to the data; provides a dialog GUI (including voice interaction); provides an admin/data page (HTML); and provides simulated-input methods (e.g., CLI commands or buttons to simulate a fall).
2. A paper (estimated 15,000 English words).
3. A literature review within 6 weeks.

Week 1 is from 2026-01-26 to 2026-02-01.