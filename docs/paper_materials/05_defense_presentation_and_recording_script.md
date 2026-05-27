# Defense Presentation and Recording Script

## 1. Presentation goals

This script helps you present the project reliably during a defense or screen recording, highlighting three core capabilities:

- Raw sensor data injection
- Semantic translation and risk recognition
- LLM-driven companion dialog

## 2. Recommended recording flow

### Scene 1: System overview

Pages:

- Dashboard
- Simulator Injection Console
- Companion Page

Key points:

- The three pages are responsible for monitoring, debugging, and interaction respectively
- Data flows from the simulator into the backend, then through the semantic translation layer and the model adapter layer

### Scene 2: Normal resting scenario

Actions:

1. Open the Simulator page
2. Select `Normal Resting`
3. Click `Inject Selected Preset Once`
4. Observe the Dashboard and Companion pages

Key points:

- The system stably processes normal inputs
- Risk level remains low
- No meaningless, frequent reminders

### Scene 3: Fever scenario

Actions:

1. Click `Fever`
2. Click `Inject Selected Preset Once`
3. Observe the semantic state and the Companion page message

Key points:

- Risk recognition is driven jointly by wrist temperature and heart rate
- The system generates reminders that feel natural without being overly alarming

### Scene 4: Anxiety / high-stress scenario

Actions:

1. Click `Anxiety`
2. Inject once or ten times
3. Open the Companion page

Key points:

- Both are “high heart rate”, but low vs. high activity distinguishes different semantic states
- Companion replies are soothing rather than purely alarm-like

### Scene 5: Fall scenario

Actions:

1. Click `Fall Event`
2. Inject once
3. Observe the Dashboard and dialog page

Key points:

- Fall detection is primarily supported by acceleration, angular velocity, and anomaly patterns
- High-risk events trigger higher-priority proactive inquiries

### Scene 6: Tunable policy controls

Actions:

1. Open the policy panel on the Companion page
2. Change cooldown time or minimum confidence
3. Re-inject a scenario

Key points:

- The system does not hard-code everything
- Proactive reminder policies can be tuned at runtime

### Scene 7: Custom scenario replay

Actions:

1. Manually adjust multiple parameters on the Simulator page
2. Save as a custom preset
3. Reload that preset and replay

Key points:

- The system supports not only fixed presets, but also experimental replay and parameter debugging

## 3. Recommended screenshot order

1. Dashboard overview
2. Simulator full-parameter tuning view
3. Preset scenarios area
4. Custom preset view
5. Companion dialog
6. High-risk reminder
7. Proactive reminder policy panel

## 4. Keywords to highlight

- Multimodal sensor data
- Semantic translation layer
- Rule engine
- Personalized baseline
- Proactive reminders
- Cooldown mechanism
- LLM-based natural language generation
- Aging-friendly interaction
- Replayable scenario injection
