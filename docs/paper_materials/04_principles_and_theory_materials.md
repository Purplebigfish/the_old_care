# Principles and Theory Materials

This file is not the main body of the paper. It is a writing-ready set of candidate content, core arguments, and the technical explanations each subsection should include for the “Principles and Theoretical Foundations” chapter.

## 1. Research background and significance

- In the context of population aging, older adults have needs not only for health monitoring, but also for emotional companionship and proactive care.
- Traditional sensor monitoring systems usually output only numbers or alarms, and do not provide natural-language interaction.
- Large language models excel at natural language generation, but they are not suitable for directly processing raw, continuous sensor time series.
- Therefore, this project adopts a three-layer path — “sensor data → semantic translation → LLM-generated interaction” — to combine continuous monitoring with natural companionship.

## 2. Principles of multimodal sensor data

- The multimodal signals in this project mainly include: heart rate, SpO2, blood pressure, motion intensity, steps, sleep stage, wrist temperature, acceleration, and angular velocity.
- Different modalities are complementary:
  - Combining heart rate with motion intensity helps distinguish exercise-related increases from abnormal increases.
  - Combining sleep stage with low activity helps distinguish sleep from ordinary resting.
  - Combining acceleration with angular velocity strengthens fall event recognition.
- Single indicators are prone to misclassification; multimodal fusion is better suited to building an explainable state recognition system.

## 3. Principles of the semantic translation layer

- Raw sensor data is high-frequency, continuous, and numeric, and is not suitable to be fed directly to an LLM.
- The semantic translation layer compresses low-level numeric signals into higher-level, interpretable states.
- It serves as an intermediate abstraction between the perception layer and the interaction layer.
- With this abstraction, responsibilities can be separated between the rule engine and the language model:
  - The rule engine recognizes states.
  - The LLM organizes natural-language expressions.

## 4. Sliding windows and feature extraction

- Individual sensor points fluctuate significantly, so a sliding window is used to compute statistical features over continuous segments.
- Common features include:
  - Mean
  - Standard deviation
  - Peak value
  - Rate of change
  - Duration of continuous low activity
  - Duration of continuous sleep
- Sliding windows help filter transient noise so the system can more stably recognize persistent states.

## 5. Rule engine principles

- In the prototype stage, a rule engine is chosen instead of complex machine learning models because it provides:
  - Strong interpretability
  - Clear thresholds
  - Easier debugging
  - Easier explanation of decision logic in the paper
- The rule engine maps features to:
  - `activity`
  - `physical_state`
  - `risk_level`
  - `event_label`
- For a capstone project and demo system, rules are often more suitable than black-box models for demonstrating system mechanisms.

## 6. Personalized baseline principles

- There are significant individual differences among older users, and fixed thresholds can be misleading.
- For example, resting heart rate varies substantially across individuals.
- This project uses each user’s resting heart-rate baseline to adjust the high-heart-rate threshold.
- Personalized baselines reflect a design direction of “transitioning from unified rules to individualized rules.”

## 7. The role of LLMs in a companion system

- The LLM does not make medical judgments; instead, it converts structured states into natural, gentle, context-appropriate companion messages.
- This reduces the impact of model hallucination on the underlying safety judgment.
- This design follows the separation-of-responsibilities principle: “rules recognize, the model expresses.”

## 8. Layered prompt design

- The prompt is split into:
  - `system prompt`
  - `user profile`
  - `semantic context`
  - `task instruction`
- This layered design helps:
  - Keep role constraints stable
  - Support user-profile expansion
  - Inject real-time states dynamically
  - Reuse prompt templates across tasks

## 9. Model adapter layer principles

- Different model services have different API formats; if business code directly depends on model APIs, coupling becomes too high.
- Therefore, this project introduces a unified adapter layer to decouple business logic from model invocation.
- The adapter layer provides:
  - A unified input/output protocol
  - Shielding of differences across model services
  - Health checks
  - Error fallback and JSON parsing

## 10. Proactive reminder mechanism principles

- Proactive reminders are not triggered immediately for every state change; they are gated by a policy decision.
- Key mechanisms include:
  - Risk level recognition
  - Minimum confidence threshold
  - Cooldown control
  - “Remind me later”
  - Read/ack handling
- The goal is to avoid repeated interruptions and improve real-world acceptability.

## 11. Aging-friendly human–computer interaction principles

- The core of aging-friendly design is not simply enlarging fonts, but reducing cognitive load and operational complexity.
- Page design should ensure:
  - Clear information grouping
  - Clear state presentation
  - Simple buttons
  - Explicit feedback
- During debugging, font size can return to normal, but the structural design should still follow aging-friendly principles.

## 12. Safety constraints and ethical boundaries

- The system does not perform medical diagnosis.
- In high-risk scenarios, it should prioritize recommending contacting family or medical support.
- Model output should avoid causing panic or overly medicalized wording.
- This system is a companion-assistance system, not a medical diagnostic device.

## 13. Suggested subsection structure for the paper

1. The significance of combining multimodal perception with emotional companionship
2. The intermediate abstraction from sensor data to semantic state
3. Rule engine and personalized baseline methods
4. LLM-driven natural-language companionship mechanism
5. Proactive reminders and aging-friendly interaction strategy
6. System safety and applicability boundaries
