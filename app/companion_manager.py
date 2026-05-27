import time
import re
from typing import Any, Dict, List, Optional, Tuple

from app.config import (
    COMPANION_HIGH_RISK_COOLDOWN_SECONDS,
    COMPANION_HISTORY_CONTEXT_LIMIT,
    COMPANION_HISTORY_CONTEXT_MAX_CHARS,
    COMPANION_INACTIVITY_COOLDOWN_SECONDS,
    COMPANION_MESSAGE_HISTORY_LIMIT,
    COMPANION_REMIND_LATER_SECONDS,
    COMPANION_WARNING_COOLDOWN_SECONDS,
)
from app.llm.service import CompanionLLMService
from app.repository import (
    clear_companion_messages,
    fetch_companion_messages,
    fetch_latest_semantic_snapshot,
    insert_companion_message,
)
from app.runtime_store import get_companion_policy_settings, save_companion_policy_settings
from app.llm.types import CompanionReply


class CompanionManager:
    _ACTIVITY_KEYWORDS = ("resting", "walking", "sedentary", "sleeping", "active", "falling")
    _PHYSICAL_KEYWORDS = ("inactive", "active", "high_stress", "low_spo2", "tachycardia", "bradycardia", "high_temperature")
    _RISK_KEYWORDS = ("low", "medium", "high")

    def __init__(self, llm_service: CompanionLLMService) -> None:
        self.llm_service = llm_service
        self.last_trigger_by_key: Dict[str, float] = {}
        self.last_semantic_signature_by_key: Dict[str, str] = {}
        self.snooze_until_by_key: Dict[str, float] = {}
        self.last_trigger_result: Dict[str, Any] = {"triggered": False, "reason": "idle"}
        self.default_policy_settings: Dict[str, Any] = {
            "inactivity_trigger_seconds": 120,
            "minimum_confidence": 0.65,
            "inactivity_cooldown_seconds": COMPANION_INACTIVITY_COOLDOWN_SECONDS,
            "warning_cooldown_seconds": COMPANION_WARNING_COOLDOWN_SECONDS,
            "high_risk_cooldown_seconds": COMPANION_HIGH_RISK_COOLDOWN_SECONDS,
            "remind_later_seconds": COMPANION_REMIND_LATER_SECONDS,
            "proactive_style_hint": "natural",
        }
        stored_settings = get_companion_policy_settings()
        self.policy_settings: Dict[str, Any] = dict(self.default_policy_settings)
        self.policy_settings.update(stored_settings)

    def get_session_state(self) -> Dict[str, Any]:
        semantic_snapshot = fetch_latest_semantic_snapshot()
        return {
            "messages": fetch_companion_messages(COMPANION_MESSAGE_HISTORY_LIMIT),
            "semantic_latest": semantic_snapshot,
            "trigger_state": self.last_trigger_result,
            "policy_settings": self.get_policy_settings(),
        }

    def get_policy_settings(self) -> Dict[str, Any]:
        return dict(self.policy_settings)

    def update_policy_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        self.policy_settings = dict(settings)
        save_companion_policy_settings(self.policy_settings)
        return {
            "status": "ok",
            "policy_settings": self.get_policy_settings(),
        }

    def reset_policy_settings(self) -> Dict[str, Any]:
        self.policy_settings = dict(self.default_policy_settings)
        save_companion_policy_settings(self.policy_settings)
        return self.get_policy_settings()

    def handle_user_message(self, user_text: str) -> Dict[str, Any]:
        cleaned_text = user_text.strip()
        insert_companion_message(
            role="user",
            message_type="user_message",
            content=cleaned_text,
            metadata={"source": "companion_page"},
        )

        semantic_snapshot = fetch_latest_semantic_snapshot()
        if semantic_snapshot is None:
            fallback_text = "I am here with you. I have not received enough sensor context yet, but you can still talk to me."
            insert_companion_message(
                role="assistant",
                message_type="assistant_reply",
                content=fallback_text,
                intent="check_in",
                urgency="low",
                metadata={"provider": "fallback"},
            )
            return {
                "assistant_message": fallback_text,
                "messages": fetch_companion_messages(COMPANION_MESSAGE_HISTORY_LIMIT),
            }

        recent_messages = self._build_trimmed_history(fetch_companion_messages(COMPANION_MESSAGE_HISTORY_LIMIT))
        response = self.llm_service.generate_chat_reply(
            semantic_snapshot=semantic_snapshot,
            user_message=cleaned_text,
            conversation_history=recent_messages,
        )
        if response.parsed_reply is not None:
            response.parsed_reply = self._state_lock_reply(response.parsed_reply, semantic_snapshot)

        if response.parsed_reply is not None:
            insert_companion_message(
                role="assistant",
                message_type="assistant_reply",
                content=response.parsed_reply.reply_text,
                source_event=semantic_snapshot.get("event_label"),
                intent=response.parsed_reply.intent,
                urgency=response.parsed_reply.urgency,
                metadata={
                    "provider": response.adapter_name,
                    "model_name": response.model_name,
                    "follow_up_question": response.parsed_reply.follow_up_question,
                    "safety_note": response.parsed_reply.safety_note,
                },
            )
            return {
                "assistant_message": response.parsed_reply.reply_text,
                "messages": fetch_companion_messages(COMPANION_MESSAGE_HISTORY_LIMIT),
                "adapter_response": response.model_dump(mode="json"),
            }

        fallback_text = "I am still here with you, but I could not prepare a full reply just now. Please try again."
        insert_companion_message(
            role="assistant",
            message_type="assistant_reply",
            content=fallback_text,
            intent="check_in",
            urgency="low",
            metadata={
                "provider": response.adapter_name,
                "model_name": response.model_name,
                "error_message": response.error_message,
            },
        )
        return {
            "assistant_message": fallback_text,
            "messages": fetch_companion_messages(COMPANION_MESSAGE_HISTORY_LIMIT),
            "adapter_response": response.model_dump(mode="json"),
        }

    def maybe_trigger_proactive_message(self, semantic_snapshot: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if semantic_snapshot is None:
            self.last_trigger_result = {"triggered": False, "reason": "no_semantic_snapshot"}
            return self.last_trigger_result

        trigger_key, cooldown_seconds = self._resolve_trigger_policy(semantic_snapshot)
        if trigger_key is None:
            self.last_trigger_result = {"triggered": False, "reason": "not_triggerable"}
            return self.last_trigger_result

        signature = self._semantic_signature(semantic_snapshot)
        now = time.time()
        last_trigger_at = self.last_trigger_by_key.get(trigger_key)
        last_signature = self.last_semantic_signature_by_key.get(trigger_key)
        snooze_until = self.snooze_until_by_key.get(trigger_key)

        if snooze_until is not None and now < snooze_until:
            remaining = max(0, int(snooze_until - now))
            self.last_trigger_result = {
                "triggered": False,
                "reason": "snoozed",
                "cooldown_remaining": remaining,
                "trigger_key": trigger_key,
            }
            return self.last_trigger_result

        if last_signature == signature and last_trigger_at is not None:
            remaining = max(0, cooldown_seconds - int(now - last_trigger_at))
            self.last_trigger_result = {"triggered": False, "reason": "same_signature", "cooldown_remaining": remaining}
            return self.last_trigger_result

        if last_trigger_at is not None and now - last_trigger_at < cooldown_seconds:
            remaining = max(0, cooldown_seconds - int(now - last_trigger_at))
            self.last_trigger_result = {"triggered": False, "reason": "cooldown_active", "cooldown_remaining": remaining}
            return self.last_trigger_result

        recent_messages = self._build_trimmed_history(fetch_companion_messages(COMPANION_MESSAGE_HISTORY_LIMIT))
        response = self.llm_service.generate_reply(
            semantic_snapshot,
            recent_messages,
            style_hint=str(self.policy_settings["proactive_style_hint"]),
        )
        if response.parsed_reply is not None:
            response.parsed_reply = self._state_lock_reply(response.parsed_reply, semantic_snapshot)
        if response.parsed_reply is None:
            self.last_trigger_result = {
                "triggered": False,
                "reason": "generation_failed",
                "error_message": response.error_message,
            }
            return self.last_trigger_result

        insert_companion_message(
            role="assistant",
            message_type="proactive_check_in",
            content=response.parsed_reply.reply_text,
            source_event=semantic_snapshot.get("event_label"),
            intent=response.parsed_reply.intent,
            urgency=response.parsed_reply.urgency,
            metadata={
                "provider": response.adapter_name,
                "model_name": response.model_name,
                "trigger_key": trigger_key,
                "state_summary": semantic_snapshot.get("state_summary"),
                "follow_up_question": response.parsed_reply.follow_up_question,
                "safety_note": response.parsed_reply.safety_note,
            },
        )
        self.last_trigger_by_key[trigger_key] = now
        self.last_semantic_signature_by_key[trigger_key] = signature
        self.last_trigger_result = {
            "triggered": True,
            "trigger_key": trigger_key,
            "signature": signature,
            "cooldown_seconds": cooldown_seconds,
            "reply_text": response.parsed_reply.reply_text,
        }
        return self.last_trigger_result

    def clear_history(self) -> Dict[str, Any]:
        clear_companion_messages()
        self.last_trigger_result = {"triggered": False, "reason": "idle"}
        self.last_trigger_by_key.clear()
        self.last_semantic_signature_by_key.clear()
        self.snooze_until_by_key.clear()
        return {
            "status": "ok",
            "messages": [],
            "trigger_state": self.last_trigger_result,
            "semantic_latest": fetch_latest_semantic_snapshot(),
        }

    def reset_trigger_state(self) -> Dict[str, Any]:
        self.last_trigger_result = {"triggered": False, "reason": "idle"}
        self.last_trigger_by_key.clear()
        self.last_semantic_signature_by_key.clear()
        self.snooze_until_by_key.clear()
        return self.last_trigger_result

    def apply_proactive_action(self, action: str, semantic_snapshot: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if semantic_snapshot is None:
            self.last_trigger_result = {"triggered": False, "reason": "no_semantic_snapshot"}
            return self.last_trigger_result

        trigger_key, cooldown_seconds = self._resolve_trigger_policy(semantic_snapshot)
        if trigger_key is None:
            self.last_trigger_result = {"triggered": False, "reason": "not_triggerable"}
            return self.last_trigger_result

        signature = self._semantic_signature(semantic_snapshot)
        now = time.time()

        if action == "mark_read":
            self.last_trigger_by_key[trigger_key] = now
            self.last_semantic_signature_by_key[trigger_key] = signature
            self.last_trigger_result = {
                "triggered": False,
                "reason": "marked_read",
                "trigger_key": trigger_key,
                "cooldown_remaining": cooldown_seconds,
            }
            insert_companion_message(
                role="system",
                message_type="system_notice",
                content="The latest proactive reminder was marked as read.",
                source_event=semantic_snapshot.get("event_label"),
                metadata={"action": "mark_read", "trigger_key": trigger_key},
            )
            return self.last_trigger_result

        if action == "remind_later":
            remind_later_seconds = int(self.policy_settings["remind_later_seconds"])
            snooze_until = now + remind_later_seconds
            self.snooze_until_by_key[trigger_key] = snooze_until
            self.last_trigger_result = {
                "triggered": False,
                "reason": "snoozed",
                "trigger_key": trigger_key,
                "cooldown_remaining": remind_later_seconds,
            }
            insert_companion_message(
                role="system",
                message_type="system_notice",
                content="The assistant will remind you again later.",
                source_event=semantic_snapshot.get("event_label"),
                metadata={
                    "action": "remind_later",
                    "trigger_key": trigger_key,
                    "remind_later_seconds": remind_later_seconds,
                },
            )
            return self.last_trigger_result

        self.last_trigger_result = {"triggered": False, "reason": "unsupported_action"}
        return self.last_trigger_result

    def _resolve_trigger_policy(self, semantic_snapshot: Dict[str, Any]) -> Tuple[Optional[str], int]:
        event_label = str(semantic_snapshot.get("event_label", "none"))
        risk_level = str(semantic_snapshot.get("risk_level", "low"))
        physical_state = str(semantic_snapshot.get("physical_state", "normal"))
        activity = str(semantic_snapshot.get("activity", "resting"))
        prompt_trigger = bool(semantic_snapshot.get("prompt_trigger", False))
        confidence = float(semantic_snapshot.get("confidence", 0.0) or 0.0)
        features = semantic_snapshot.get("features", {}) or {}
        low_motion_duration_seconds = int(features.get("low_motion_duration_seconds", 0) or 0)

        if not prompt_trigger:
            return None, 0
        if confidence < float(self.policy_settings["minimum_confidence"]):
            return None, 0
        if event_label in ("fall_detected", "post_fall_monitoring") or risk_level == "high":
            return "high_risk:{0}".format(event_label), int(self.policy_settings["high_risk_cooldown_seconds"])
        if physical_state in ("low_spo2", "high_stress", "bradycardia", "tachycardia", "high_temperature") or risk_level == "medium":
            return "warning:{0}:{1}".format(physical_state, event_label), int(self.policy_settings["warning_cooldown_seconds"])
        if activity == "sedentary":
            if low_motion_duration_seconds < int(self.policy_settings["inactivity_trigger_seconds"]):
                return None, 0
            return "inactive:sedentary", int(self.policy_settings["inactivity_cooldown_seconds"])
        return None, 0

    def _semantic_signature(self, semantic_snapshot: Dict[str, Any]) -> str:
        return "{0}|{1}|{2}|{3}".format(
            semantic_snapshot.get("timestamp"),
            semantic_snapshot.get("activity"),
            semantic_snapshot.get("physical_state"),
            semantic_snapshot.get("event_label"),
        )

    def _build_trimmed_history(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        trimmed = messages[-COMPANION_HISTORY_CONTEXT_LIMIT:]
        collected: List[Dict[str, Any]] = []
        total_chars = 0
        for message in reversed(trimmed):
            compact_message = {
                "role": message.get("role"),
                "message_type": message.get("message_type"),
                "content": message.get("content", ""),
                "intent": message.get("intent"),
                "urgency": message.get("urgency"),
            }
            char_count = len(compact_message["content"])
            if collected and total_chars + char_count > COMPANION_HISTORY_CONTEXT_MAX_CHARS:
                break
            total_chars += char_count
            collected.append(compact_message)
        collected.reverse()
        return collected

    def _state_lock_reply(self, reply: CompanionReply, semantic_snapshot: Dict[str, Any]) -> CompanionReply:
        """Force assistant wording to align with current semantic state for demo consistency."""
        activity = str(semantic_snapshot.get("activity", "unknown"))
        features = semantic_snapshot.get("features", {}) or {}
        latest_label = str(features.get("latest_activity_label") or activity)
        physical_state = str(semantic_snapshot.get("physical_state", "unknown"))
        risk_level = str(semantic_snapshot.get("risk_level", "low"))
        original = self._strip_state_prefixes(str(reply.reply_text or "").strip())
        if self._has_state_conflict(original, activity, latest_label, physical_state, risk_level):
            body = self._state_guided_fallback(activity, latest_label, physical_state, risk_level)
        else:
            body = original
        locked = reply.model_copy(deep=True)
        locked.reply_text = body
        return locked

    @staticmethod
    def _strip_state_prefixes(text: str) -> str:
        patterns = (
            r"^\s*Current monitored state:\s*activity=[^\.]+?\.\s*",
            r"^\s*Current detected status:\s*activity=[^\.]+?\.\s*",
        )
        out = text
        changed = True
        while changed and out:
            changed = False
            for pattern in patterns:
                new_out = re.sub(pattern, "", out, flags=re.IGNORECASE)
                if new_out != out:
                    out = new_out.lstrip()
                    changed = True
        return out

    def _has_state_conflict(
        self,
        text: str,
        activity: str,
        latest_label: str,
        physical_state: str,
        risk_level: str,
    ) -> bool:
        lowered = str(text or "").lower()
        if not lowered:
            return False
        allowed = {activity.lower(), latest_label.lower(), physical_state.lower(), risk_level.lower()}

        def conflicts_from_keywords(keywords: Tuple[str, ...]) -> bool:
            for word in keywords:
                if re.search(r"\b{0}\b".format(re.escape(word.lower())), lowered) and word.lower() not in allowed:
                    return True
            return False

        if conflicts_from_keywords(self._ACTIVITY_KEYWORDS):
            return True
        if conflicts_from_keywords(self._PHYSICAL_KEYWORDS):
            return True
        if re.search(r"\brisk\b", lowered) and conflicts_from_keywords(self._RISK_KEYWORDS):
            return True
        return False

    def _state_guided_fallback(self, activity: str, latest_label: str, physical_state: str, risk_level: str) -> str:
        if risk_level == "high":
            return (
                "I am focusing on your immediate safety now. "
                "Please sit or lie down in a safe place and contact family or medical support right away."
            )
        if physical_state == "high_stress":
            return (
                "You look stressed right now. Let's take a slow breath together and rest for a moment."
            )
        if physical_state in ("low_spo2", "tachycardia", "bradycardia", "high_temperature"):
            return (
                "I notice an important physical change. Please pause activity, rest, and seek support if symptoms continue."
            )
        if latest_label == "walking" or activity == "active":
            return "You are currently moving. Please keep a comfortable pace and drink some water if needed."
        if activity == "sedentary":
            return "You have been inactive for a while. A short gentle stretch may help."
        if activity == "sleeping":
            return "You appear to be sleeping. I will keep this brief and avoid disturbing you."
        return "I am here with you. Let's continue based on your current monitored state."
