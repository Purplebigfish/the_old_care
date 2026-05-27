# Phase 3: Model I/O Protocol and Adapter Layer Design

## Goals

In phase 3, we do not deploy a real model yet. Instead, we first implement three foundational pieces needed for later local deployment or self-hosted cloud deployment:

1. A unified English-output strategy
2. A model input/output protocol
3. A swappable model adapter layer

With this in place, integrating local Ollama, moving to a more powerful machine, or switching to cloud deployment should not require rewriting the business layer.

## English output strategy

Starting from phase 3, all user-facing content uses English:

- Prompts are in English
- Model replies are in English
- Output structures are designed for English interaction

Internal dev notes and some documentation may remain in another language without affecting the final deliverable.

## Input protocol

Model input is no longer a single plain string, but a structured `PromptPackage`.

### Input structure includes

#### 1. `system_prompt`

Defines the model role, safety rules, and English-output requirements.

#### 2. `user_prompt`

Contains the following structured content:

- `user_profile`
- `semantic_context`
- `task`
- `response_requirements`

#### 3. `output_schema`

Explicitly requires the model to return JSON rather than free-form text.

#### 4. `generation_config`

Defines:

- `temperature`
- `top_p`
- `max_tokens`
- `output_language`

## Semantic context fields

The current protocol requires the semantic layer to provide:

- `timestamp`
- `device_id`
- `activity`
- `event_label`
- `physical_state`
- `risk_level`
- `confidence`
- `prompt_trigger`
- `state_summary`
- `reason_codes`
- `features`

## User profile fields

The default user profile includes:

- `user_id`
- `preferred_name`
- `age_group`
- `language`
- `relationship_style`
- `tone_preference`
- `communication_preferences`
- `health_notes`

This can be extended later based on use cases or presentation requirements.

## Output protocol

The model must return JSON that matches the following structure:

```json
{
  "reply_text": "You have been sitting for a while. Would you like to stand up and stretch a little?",
  "tone": "encouraging",
  "intent": "encourage_movement",
  "urgency": "low",
  "should_speak": true,
  "follow_up_question": "Would a short walk feel comfortable now?",
  "safety_note": null
}
```

### Output field descriptions

- `reply_text`: the English reply shown or spoken to the user
- `tone`: tone label
- `intent`: intent of the reply
- `urgency`: urgency level
- `should_speak`: whether TTS playback is recommended
- `follow_up_question`: optional follow-up question
- `safety_note`: extra safety note for high-risk scenarios

## Adapter layer design

The implementation provides a unified adapter interface:

- `BaseModelAdapter`

And two implementations:

### 1. `MockModelAdapter`

Purpose:

- enable the phase-3 business pipeline before deploying a real model
- validate the Prompt -> Adapter -> JSON output flow

### 2. `OllamaModelAdapter`

Purpose:

- plug in local models such as `Qwen2.5-7B-Instruct` later
- default target URL is `http://127.0.0.1:11434`

## Why implement adapters first

This is a common engineering approach: the business layer should not directly depend on a specific model API.

With this design:

- local development can start with `mock`
- local deployment can switch to `ollama`
- cloud migration only requires adding a `vllm` adapter (or others)

Business logic does not need to be rewritten.

## New files

- `app/llm/types.py`
- `app/llm/prompt_builder.py`
- `app/llm/adapters.py`
- `app/llm/service.py`

## New endpoints

### `GET /api/llm/protocol`

View the current input/output protocol.

### `GET /api/llm/preview`

Generate a full PromptPackage preview based on the latest semantic snapshot.

### `POST /api/llm/generate`

Run one generation using the current adapter layer.

The default provider is `mock`, so this endpoint works even before a real model is deployed, and is used to validate the phase-3 main pipeline.

## Recommended next steps

1. Validate the phase-3 calling flow using the `mock` adapter
2. Deploy `Qwen2.5-7B-Instruct` locally
3. Switch provider from `mock` to `ollama`
4. Tune prompts and output style
5. Decide whether to migrate to a more powerful machine or the cloud
