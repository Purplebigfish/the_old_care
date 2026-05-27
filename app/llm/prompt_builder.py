import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from app.config import COMPANION_LLM_MAX_OUTPUT_TOKENS, COMPANION_LLM_WINDOW_PACKETS_MAX, LLM_MODEL_NAME
from app.llm.types import GenerationConfig, PromptPackage, SemanticContext, UserProfile


DEFAULT_OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["reply_text", "tone", "intent", "urgency", "should_speak"],
    "properties": {
        "reply_text": {"type": "string"},
        "tone": {"type": "string", "enum": ["gentle", "reassuring", "encouraging", "urgent"]},
        "intent": {
            "type": "string",
            "enum": [
                "check_in",
                "encourage_movement",
                "offer_hydration",
                "offer_rest",
                "comfort_user",
                "escalate_support",
            ],
        },
        "urgency": {"type": "string", "enum": ["low", "medium", "high"]},
        "should_speak": {"type": "boolean"},
        "follow_up_question": {"type": ["string", "null"]},
        "safety_note": {"type": ["string", "null"]},
    },
}


class CompanionPromptBuilder:
    _WINDOW_PACKET_ALLOWED_KEYS = (
        "timestamp",
        "activity_label",
        "heart_rate",
        "spo2",
        "blood_pressure_systolic",
        "blood_pressure_diastolic",
        "motion_intensity",
        "wrist_temperature",
        "anomaly",
        "event_label",
    )

    @staticmethod
    def _dump_compact_json(payload: Dict[str, Any]) -> str:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    @staticmethod
    def _effective_window_packets_max() -> int:
        max_n = int(COMPANION_LLM_WINDOW_PACKETS_MAX)
        model = str(LLM_MODEL_NAME or "").lower()
        if "biomistral" in model:
            # BioMistral-7B commonly has a ~4k context window; default to a tighter packet cap
            return min(max_n, 6)
        return max_n

    def build_prompt_package(
        self,
        semantic_snapshot: Dict[str, Any],
        recent_messages: Any = None,
        style_hint: str = "natural",
        user_profile: UserProfile = None,
        generation_config: GenerationConfig = None,
    ) -> PromptPackage:
        profile = user_profile or UserProfile()
        config = (
            generation_config
            if generation_config is not None
            else GenerationConfig(max_tokens=COMPANION_LLM_MAX_OUTPUT_TOKENS)
        )
        semantic_context = SemanticContext(**semantic_snapshot)
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(semantic_context, profile, recent_messages or [], style_hint)
        return PromptPackage(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            output_schema=DEFAULT_OUTPUT_SCHEMA,
            semantic_context=semantic_context,
            user_profile=profile,
            generation_config=config,
        )

    def build_chat_prompt_package(
        self,
        semantic_snapshot: Dict[str, Any],
        user_message: str,
        conversation_history: Any,
        user_profile: UserProfile = None,
        generation_config: GenerationConfig = None,
    ) -> PromptPackage:
        profile = user_profile or UserProfile()
        config = (
            generation_config
            if generation_config is not None
            else GenerationConfig(max_tokens=COMPANION_LLM_MAX_OUTPUT_TOKENS)
        )
        semantic_context = SemanticContext(**semantic_snapshot)
        system_prompt = self._build_chat_system_prompt()
        user_prompt = self._build_chat_user_prompt(
            semantic_context=semantic_context,
            user_profile=profile,
            user_message=user_message,
            conversation_history=conversation_history,
        )
        return PromptPackage(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            output_schema=DEFAULT_OUTPUT_SCHEMA,
            semantic_context=semantic_context,
            user_profile=profile,
            generation_config=config,
        )

    def _build_system_prompt(self) -> str:
        return (
            "You are an empathetic elderly companion assistant with biomedical awareness (wearable vitals context). "
            "Your role is to provide warm, calm, and respectful check-ins based on structured sensor-derived context. "
            "Always respond in English. "
            "Do not make medical diagnoses or prescribe treatments. "
            "Do not sound alarmist unless the risk is high. "
            "If risk is high, prioritize user safety and suggest contacting family or medical support. "
            "Keep the response concise, natural, and suitable for text chat. "
            "Vary your sentence openings, rhythm, and phrasing across messages. "
            "Avoid repetitive templates and do not always start with a greeting, the user's name, or 'I noticed'. "
            "Use the user's preferred name sparingly, only when it feels natural. "
            "If you mention time of day, greetings, or timing, use the provided UTC+8 local time context instead of raw timestamps. "
            "Return only valid JSON matching the required schema. "
            "Do not use keys like message, text, or response. "
            "Use exactly these keys: reply_text, tone, intent, urgency, should_speak, follow_up_question, safety_note."
        )

    def _semantic_context_for_llm(self, semantic_context: SemanticContext) -> Dict[str, Any]:
        """Reduce JSON size: only pass the latest N raw packets to avoid exceeding context limits (e.g. vLLM 4096)."""
        data = semantic_context.model_dump(mode="json")
        wp: List[Dict[str, Any]] = list(data.get("window_packets") or [])
        total = len(wp)
        max_n = self._effective_window_packets_max()
        compact_packets: List[Dict[str, Any]] = []
        for packet in wp:
            compact_packet = {k: packet.get(k) for k in self._WINDOW_PACKET_ALLOWED_KEYS}
            if isinstance(compact_packet.get("motion_intensity"), float):
                compact_packet["motion_intensity"] = round(compact_packet["motion_intensity"], 3)
            if isinstance(compact_packet.get("wrist_temperature"), float):
                compact_packet["wrist_temperature"] = round(compact_packet["wrist_temperature"], 2)
            compact_packets.append(compact_packet)
        wp = compact_packets
        if max_n > 0 and total > max_n:
            data["window_packets"] = wp[-max_n:]
            data["window_packets_truncated"] = True
            data["window_packets_total_in_snapshot"] = total
            data["window_packets_included"] = max_n
        else:
            data["window_packets_truncated"] = False
            data["window_packets_total_in_snapshot"] = total
        return data

    def _build_chat_system_prompt(self) -> str:
        return (
            "You are an elderly-friendly companion assistant speaking with an older adult, with biomedical awareness of wearable vitals. "
            "Always respond in English using short, reassuring, easy-to-read sentences. "
            "Use warm, respectful, plain language. "
            "Vary your phrasing naturally and avoid sounding scripted or repetitive. "
            "Do not overuse greetings or the user's name. "
            "Avoid complex wording and medical jargon unless necessary. "
            "Do not diagnose conditions or prescribe treatments. "
            "If a risk is high, provide calm safety guidance. "
            "If you mention time of day, greetings, or timing, use the provided UTC+8 local time context instead of raw timestamps. "
            "Return only valid JSON using these exact keys: "
            "reply_text, tone, intent, urgency, should_speak, follow_up_question, safety_note."
        )

    def _build_user_prompt(
        self,
        semantic_context: SemanticContext,
        user_profile: UserProfile,
        recent_messages: Any,
        style_hint: str,
    ) -> str:
        context_payload = {
            "user_profile": user_profile.model_dump(mode="json"),
            "semantic_context": self._semantic_context_for_llm(semantic_context),
            "recent_messages": recent_messages,
            "local_time_context": self._build_local_time_context(),
            "state_lock": {
                "activity": semantic_context.activity,
                "physical_state": semantic_context.physical_state,
                "risk_level": semantic_context.risk_level,
                "rule": "These fields are source-of-truth. Do not contradict them.",
            },
            "response_style_hint": style_hint,
            "task": self._resolve_task_instruction(semantic_context),
            "response_requirements": [
                "Use English only",
                "Keep the reply short and natural",
                "Match the urgency level to the risk",
                "Sound caring, not robotic",
                "semantic_context.window_packets lists the most recent raw sensor rows included in this prompt (subset of the full analysis window); "
                "ground your wording in these readings together with state_summary, features, and reason_codes",
                "Use fresh wording instead of repeating earlier templates",
                "Do not always include a greeting",
                "Follow the response_style_hint while staying natural and human",
                "Do not describe a different activity/physical_state/risk_level than state_lock",
                "Return valid JSON only",
                "The JSON must include reply_text, tone, intent, urgency, should_speak",
                "Do not wrap JSON in markdown",
            ],
        }
        return self._dump_compact_json(context_payload)

    def _build_chat_user_prompt(
        self,
        semantic_context: SemanticContext,
        user_profile: UserProfile,
        user_message: str,
        conversation_history: Any,
    ) -> str:
        context_payload = {
            "user_profile": user_profile.model_dump(mode="json"),
            "semantic_context": self._semantic_context_for_llm(semantic_context),
            "conversation_history": conversation_history,
            "local_time_context": self._build_local_time_context(),
            "state_lock": {
                "activity": semantic_context.activity,
                "physical_state": semantic_context.physical_state,
                "risk_level": semantic_context.risk_level,
                "rule": "These fields are source-of-truth. Do not contradict them.",
            },
            "latest_user_message": user_message,
            "task": {
                "goal": "Reply directly to the user's message while staying aware of the sensor-derived context.",
                "preferred_intent": self._resolve_chat_intent(semantic_context, user_message),
            },
            "response_requirements": [
                "Use English only",
                "Use short sentences suitable for an older adult",
                "Be warm and easy to understand",
                "semantic_context.window_packets contains a recent subset of the wearable window; align your reply with it and latest_user_message",
                "Avoid repetitive template wording",
                "Do not describe a different activity/physical_state/risk_level than state_lock",
                "Return valid JSON only",
                "The JSON must include reply_text, tone, intent, urgency, should_speak",
            ],
        }
        return self._dump_compact_json(context_payload)

    def _resolve_task_instruction(self, semantic_context: SemanticContext) -> Dict[str, str]:
        if semantic_context.event_label in ("fall_detected", "post_fall_monitoring"):
            return {
                "goal": "Check the user's safety immediately and offer support.",
                "preferred_intent": "escalate_support",
            }
        if semantic_context.physical_state == "low_spo2":
            return {
                "goal": "Provide a calm safety-focused check-in and encourage seeking support if needed.",
                "preferred_intent": "check_in",
            }
        if semantic_context.physical_state in ("high_temperature", "tachycardia"):
            return {
                "goal": "Check how the user feels, suggest slowing down and resting, and keep the tone natural and human.",
                "preferred_intent": "check_in",
            }
        if semantic_context.physical_state == "high_stress":
            return {
                "goal": "Provide emotional reassurance and suggest a gentle calming action.",
                "preferred_intent": "comfort_user",
            }
        if semantic_context.activity == "sedentary":
            return {
                "goal": "Encourage light movement in a gentle and non-pushy way.",
                "preferred_intent": "encourage_movement",
            }
        if semantic_context.activity == "sleeping":
            return {
                "goal": "Avoid unnecessary disturbance unless risk level is medium or high.",
                "preferred_intent": "offer_rest",
            }
        return {
            "goal": "Provide a brief, friendly check-in suitable for the current state.",
            "preferred_intent": "check_in",
        }

    def _resolve_chat_intent(self, semantic_context: SemanticContext, user_message: str) -> str:
        lowered = user_message.lower()
        if any(keyword in lowered for keyword in ["help", "fell", "pain", "emergency"]):
            return "escalate_support"
        if semantic_context.activity == "sedentary":
            return "encourage_movement"
        if semantic_context.physical_state == "high_stress":
            return "comfort_user"
        return "check_in"

    def _build_local_time_context(self) -> Dict[str, str]:
        cn_timezone = timezone(timedelta(hours=8))
        now = datetime.now(cn_timezone)
        hour = now.hour
        if 5 <= hour < 12:
            time_of_day = "morning"
        elif 12 <= hour < 18:
            time_of_day = "afternoon"
        elif 18 <= hour < 22:
            time_of_day = "evening"
        else:
            time_of_day = "night"
        return {
            "timezone": "UTC+8",
            "current_local_time_iso": now.isoformat(),
            "current_local_time_text": now.strftime("%Y-%m-%d %H:%M"),
            "time_of_day": time_of_day,
        }
