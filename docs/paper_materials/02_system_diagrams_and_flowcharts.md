# System Diagrams and Flowcharts

## 1. Overall system architecture

```mermaid
flowchart LR
    A[Simulator / Multimodal Data Source] --> B[FastAPI Backend]
    B --> C[SQLite]
    B --> D[Semantic Translation Engine]
    D --> E[Semantic Snapshot]
    E --> F[Prompt Builder]
    F --> G[Model Adapter Layer]
    G --> H[Cloud LLM or Local LLM]
    H --> I[Companion Manager]
    I --> J[Companion Page]
    B --> K[Dashboard]
    B --> L[Simulator Injection Console]
```

Suggested caption:

Figure X shows the overall architecture from simulator input to backend processing, semantic translation, and LLM-generated companion replies.

## 2. Data flow: raw data to semantic state

```mermaid
flowchart TD
    A[Raw Sensor Packet] --> B[Validation]
    B --> C[Sensor Records Table]
    C --> D[Sliding Window]
    D --> E[Feature Extraction]
    E --> F[Rule Engine]
    F --> G[Semantic Snapshot]
    G --> H[Prompt Trigger Decision]
    H --> I[LLM Prompt Package]
    I --> J[LLM Response]
    J --> K[Conversation History]
    G --> L[Dashboard Semantic Panel]
```

Suggested caption:

Figure X shows how raw sensor data is processed into structured semantic states, which then drive the LLM and frontend display.

## 3. Semantic translation layer flow

```mermaid
flowchart TD
    A[Packet Window] --> B[Heart Rate Features]
    A --> C[SpO2 Features]
    A --> D[Motion Features]
    A --> E[Sleep Features]
    A --> F[Temperature Features]
    B --> G[Rule Engine]
    C --> G
    D --> G
    E --> G
    F --> G
    G --> H[Activity]
    G --> I[Physical State]
    G --> J[Risk Level]
    G --> K[Prompt Trigger]
    H --> L[Semantic Snapshot JSON]
    I --> L
    J --> L
    K --> L
```

Suggested caption:

Figure X illustrates the core mechanism of the semantic translation layer: mapping multi-dimensional features into a unified semantic state object via a rule engine.

## 4. Proactive reminders and cooldown mechanism

```mermaid
flowchart TD
    A[New Semantic Snapshot] --> B{Prompt Trigger?}
    B -- No --> C[No Proactive Message]
    B -- Yes --> D{Confidence Meets Threshold?}
    D -- No --> C
    D -- Yes --> E{High Risk / Warning / Inactivity}
    E --> F{Cooldown Active?}
    F -- Yes --> G[Skip Trigger]
    F -- No --> H{Snoozed?}
    H -- Yes --> I[Wait Until Snooze Ends]
    H -- No --> J[Build Prompt]
    J --> K[Generate LLM Reply]
    K --> L[Store Companion Message]
    L --> M[Show on Companion Page]
```

Suggested caption:

Figure X shows the trigger logic of the proactive reminder module, cooldown control, and user-interaction branches.

## 5. Model adapter layer structure

```mermaid
classDiagram
    class CompanionLLMService {
      +build_prompt_package()
      +generate_reply()
      +generate_chat_reply()
      +health_check()
    }

    class CompanionPromptBuilder {
      +build_prompt_package()
      +build_chat_prompt_package()
    }

    class BaseModelAdapter {
      <<abstract>>
      +generate()
      +health_check()
    }

    class OllamaModelAdapter
    class OpenAICompatibleModelAdapter
    class MockModelAdapter

    CompanionLLMService --> CompanionPromptBuilder
    CompanionLLMService --> BaseModelAdapter
    BaseModelAdapter <|-- OllamaModelAdapter
    BaseModelAdapter <|-- OpenAICompatibleModelAdapter
    BaseModelAdapter <|-- MockModelAdapter
```

Suggested caption:

Figure X shows how the adapter layer hides differences across model services behind a unified interface.

## 6. Page relationship diagram

```mermaid
flowchart LR
    A[Dashboard] --> B[Observe Vital Signs and Semantic State]
    C[Simulator Injection Console] --> D[Adjust Input Packets]
    D --> A
    D --> E[Semantic Engine]
    E --> F[Companion Page]
    F --> G[Proactive Message / User Chat]
```

Suggested caption:

Figure X shows the functional division and interaction relationships among the three main pages.
