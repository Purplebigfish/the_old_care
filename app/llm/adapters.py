import json
import os
import re
import socket
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
from urllib import error, request

from pydantic import ValidationError

from app.llm.types import AdapterResponse, CompanionReply, PromptPackage


class BaseModelAdapter(ABC):
    def __init__(self, adapter_name: str, model_name: str) -> None:
        self.adapter_name = adapter_name
        self.model_name = model_name

    @abstractmethod
    def generate(self, prompt_package: PromptPackage) -> AdapterResponse:
        raise NotImplementedError

    def health_check(self) -> Dict[str, Any]:
        return {
            "ok": True,
            "available_models": [self.model_name],
            "configured_model_present": True,
            "provider": self.adapter_name,
        }


class MockModelAdapter(BaseModelAdapter):
    def __init__(self) -> None:
        super().__init__(adapter_name="mock", model_name="mock-companion-v1")

    def generate(self, prompt_package: PromptPackage) -> AdapterResponse:
        semantic = prompt_package.semantic_context
        if semantic.event_label in ("fall_detected", "post_fall_monitoring"):
            reply = CompanionReply(
                reply_text="I noticed a possible fall. Are you okay? If you need help, I can suggest contacting family or medical support.",
                tone="urgent",
                intent="escalate_support",
                urgency="high",
                should_speak=True,
                follow_up_question="Would you like me to help you contact someone?",
                safety_note="High-risk event detected. Safety check is recommended.",
            )
        elif semantic.physical_state == "high_stress":
            reply = CompanionReply(
                reply_text="You seem a little tense right now. Let's take a slow breath and rest for a moment.",
                tone="reassuring",
                intent="comfort_user",
                urgency="medium",
                should_speak=True,
                follow_up_question="Would you like a short calming reminder?",
            )
        elif semantic.activity == "sedentary":
            reply = CompanionReply(
                reply_text="You have been inactive for a while. Would you like to stand up and stretch a little?",
                tone="encouraging",
                intent="encourage_movement",
                urgency="low",
                should_speak=True,
                follow_up_question="Would a short walk feel comfortable now?",
            )
        else:
            reply = CompanionReply(
                reply_text="How are you feeling right now? I am here with you.",
                tone="gentle",
                intent="check_in",
                urgency="low",
                should_speak=True,
            )
        return AdapterResponse(
            adapter_name=self.adapter_name,
            model_name=self.model_name,
            raw_text=reply.model_dump_json(),
            parsed_reply=reply,
            success=True,
        )


class OllamaModelAdapter(BaseModelAdapter):
    def __init__(self, base_url: str, model_name: str, timeout_seconds: int = 600) -> None:
        super().__init__(adapter_name="ollama", model_name=model_name)
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def generate(self, prompt_package: PromptPackage) -> AdapterResponse:
        payload = {
            "model": self.model_name,
            "system": prompt_package.system_prompt,
            "prompt": prompt_package.user_prompt,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": prompt_package.generation_config.temperature,
                "top_p": prompt_package.generation_config.top_p,
                "num_predict": prompt_package.generation_config.max_tokens,
            },
        }
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            "{0}/api/generate".format(self.base_url),
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as response:
                raw_response = json.loads(response.read().decode("utf-8"))
            response_text = raw_response.get("response", "").strip()
            parsed_reply = self._parse_reply(response_text, prompt_package)
            if parsed_reply is None and response_text:
                parsed_reply = self._reply_from_plain_text(response_text, prompt_package)
            return AdapterResponse(
                adapter_name=self.adapter_name,
                model_name=self.model_name,
                raw_text=response_text,
                parsed_reply=parsed_reply,
                success=parsed_reply is not None,
                error_message=None if parsed_reply is not None else "Failed to parse model JSON output",
            )
        except error.URLError as exc:
            return AdapterResponse(
                adapter_name=self.adapter_name,
                model_name=self.model_name,
                raw_text="",
                parsed_reply=None,
                success=False,
                error_message="Ollama request failed: {0}".format(exc),
            )
        except socket.timeout:
            return AdapterResponse(
                adapter_name=self.adapter_name,
                model_name=self.model_name,
                raw_text="",
                parsed_reply=None,
                success=False,
                error_message="Ollama request timed out after {0} seconds".format(self.timeout_seconds),
            )

    def _parse_reply(self, response_text: str, prompt_package: PromptPackage) -> Optional[CompanionReply]:
        try:
            payload = json.loads(response_text)
            return self._coerce_reply(payload, prompt_package)
        except (json.JSONDecodeError, TypeError, ValueError):
            extracted_json = self._extract_json_object(response_text)
            if extracted_json is None:
                return None
            try:
                payload = json.loads(extracted_json)
                return self._coerce_reply(payload, prompt_package)
            except (json.JSONDecodeError, TypeError, ValueError):
                return None

    def _extract_json_object(self, response_text: str) -> Optional[str]:
        stripped = response_text.strip()
        if stripped.startswith("```"):
            lines = stripped.splitlines()
            if len(lines) >= 3:
                stripped = "\n".join(lines[1:-1]).strip()
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        return stripped[start : end + 1]

    def _reply_from_plain_text(self, response_text: str, prompt_package: PromptPackage) -> Optional[CompanionReply]:
        """If the model ignores JSON mode, use visible prose as the reply."""
        cleaned = response_text.strip()
        if not cleaned:
            return None
        if cleaned.startswith("{") and cleaned.endswith("}"):
            return None
        cleaned = self._enforce_semantic_consistency_in_text(cleaned, prompt_package)
        defaults = self._default_style_from_semantic(prompt_package)
        try:
            return CompanionReply(
                reply_text=cleaned[:4000],
                tone=defaults["tone"],
                intent=defaults["intent"],
                urgency=defaults["urgency"],
                should_speak=True,
                follow_up_question=None,
                safety_note=defaults["safety_note"],
            )
        except ValidationError:
            return None

    def _extract_reply_text_from_payload(self, payload: Any) -> Optional[str]:
        if not isinstance(payload, dict):
            return None
        keys = (
            "reply_text",
            "reply",
            "assistant_reply",
            "answer",
            "message",
            "text",
            "content",
            "output",
            "response",
        )
        for key in keys:
            raw = payload.get(key)
            if raw is None:
                continue
            if isinstance(raw, dict):
                nested = self._extract_reply_text_from_payload(raw)
                if nested:
                    return nested
                continue
            s = str(raw).strip()
            if s:
                return s
        return None

    def _default_style_from_semantic(self, prompt_package: PromptPackage) -> Dict[str, Any]:
        semantic = prompt_package.semantic_context
        tone = "gentle"
        intent = "check_in"
        urgency = "low"
        safety_note = None
        if semantic.event_label in ("fall_detected", "post_fall_monitoring") or semantic.risk_level == "high":
            tone = "urgent"
            intent = "escalate_support"
            urgency = "high"
            safety_note = "High-risk state detected. Consider family or medical support."
        elif semantic.physical_state == "high_stress":
            tone = "reassuring"
            intent = "comfort_user"
            urgency = "medium"
        elif semantic.activity == "sedentary":
            tone = "encouraging"
            intent = "encourage_movement"
            urgency = "low"
        return {
            "tone": tone,
            "intent": intent,
            "urgency": urgency,
            "safety_note": safety_note,
        }

    def _coerce_reply(self, payload: Dict[str, Any], prompt_package: PromptPackage) -> Optional[CompanionReply]:
        if not isinstance(payload, dict):
            return None
        text = self._extract_reply_text_from_payload(payload)
        if not text:
            return None
        text = self._enforce_semantic_consistency_in_text(text, prompt_package)

        defaults = self._default_style_from_semantic(prompt_package)

        def pick_field(raw: Any, normalizer: Any, fallback: str) -> str:
            if raw is None:
                return fallback
            if isinstance(raw, str) and not raw.strip():
                return fallback
            return normalizer(raw)

        tone = pick_field(payload.get("tone"), self._normalize_tone, defaults["tone"])
        intent = pick_field(payload.get("intent"), self._normalize_intent, defaults["intent"])
        urgency = pick_field(payload.get("urgency"), self._normalize_urgency, defaults["urgency"])
        safety = self._normalize_optional_text(payload.get("safety_note")) or defaults["safety_note"]

        try:
            return CompanionReply(
                reply_text=text,
                tone=tone,
                intent=intent,
                urgency=urgency,
                should_speak=bool(payload.get("should_speak", True)),
                follow_up_question=self._normalize_optional_text(payload.get("follow_up_question")),
                safety_note=safety,
            )
        except ValidationError:
            return CompanionReply(
                reply_text=text[:4000],
                tone="gentle",
                intent="check_in",
                urgency="low",
                should_speak=True,
                follow_up_question=None,
                safety_note=defaults["safety_note"],
            )

    def _enforce_semantic_consistency_in_text(self, text: str, prompt_package: PromptPackage) -> str:
        semantic = prompt_package.semantic_context
        activity = str(getattr(semantic, "activity", "") or "").strip()
        if not text:
            return text
        normalized = text.strip()
        normalized = self._rewrite_conflicting_activity_phrases(normalized, activity)
        return normalized

    def _rewrite_conflicting_activity_phrases(self, text: str, activity: str) -> str:
        known = ("resting", "walking", "sedentary", "sleeping")
        if activity not in known:
            return text
        out = text
        for label in known:
            if label == activity:
                continue
            out = re.sub(
                r"\b(you(?:'re| are| have been| seem| look)?\s*)(?:currently\s+)?{0}\b".format(re.escape(label)),
                r"\1{0}".format(activity),
                out,
                flags=re.IGNORECASE,
            )
            out = re.sub(
                r"\b(currently|now)\s+{0}\b".format(re.escape(label)),
                r"\1 {0}".format(activity),
                out,
                flags=re.IGNORECASE,
            )
        return out

    def _normalize_tone(self, tone_value: Any) -> str:
        value = str(tone_value or "").strip().lower()
        if "urgent" in value:
            return "urgent"
        if "reassur" in value or "calm" in value:
            return "reassuring"
        if "encourag" in value or "motiv" in value:
            return "encouraging"
        return "gentle"

    def _normalize_intent(self, intent_value: Any) -> str:
        value = str(intent_value or "").strip().lower()
        if "escalate" in value or "support" in value or "contact" in value:
            return "escalate_support"
        if "comfort" in value or "calm" in value:
            return "comfort_user"
        if "hydra" in value or "drink" in value:
            return "offer_hydration"
        if "rest" in value or "sleep" in value:
            return "offer_rest"
        if "move" in value or "walk" in value or "stretch" in value or "encourage" in value:
            return "encourage_movement"
        return "check_in"

    def _normalize_urgency(self, urgency_value: Any) -> str:
        value = str(urgency_value or "").strip().lower()
        if value == "high":
            return "high"
        if value == "medium":
            return "medium"
        return "low"

    def _normalize_optional_text(self, value: Any) -> Optional[str]:
        if value is None:
            return None
        normalized = str(value).strip()
        return normalized or None

    def health_check(self) -> Dict[str, Any]:
        req = request.Request(
            "{0}/api/tags".format(self.base_url),
            method="GET",
        )
        try:
            with request.urlopen(req, timeout=10) as response:
                payload = json.loads(response.read().decode("utf-8"))
            model_names = [model.get("name", "") for model in payload.get("models", [])]
            return {
                "ok": True,
                "available_models": model_names,
                "configured_model_present": self.model_name in model_names,
            }
        except error.URLError as exc:
            return {
                "ok": False,
                "available_models": [],
                "configured_model_present": False,
                "error_message": "Ollama health check failed: {0}".format(exc),
            }


class OpenAICompatibleModelAdapter(OllamaModelAdapter):
    def __init__(
        self,
        base_url: str,
        model_name: str,
        api_key: str = "",
        timeout_seconds: int = 180,
    ) -> None:
        super().__init__(base_url=base_url, model_name=model_name, timeout_seconds=timeout_seconds)
        self.adapter_name = "openai_compatible"
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    def _openai_post_chat_completions(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer {0}".format(self.api_key)
        req = request.Request(
            "{0}/chat/completions".format(self.base_url),
            data=body,
            headers=headers,
            method="POST",
        )
        with request.urlopen(req, timeout=self.timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))

    @staticmethod
    def _http_error_detail(exc: error.HTTPError) -> str:
        try:
            raw = exc.read().decode("utf-8", errors="replace").strip()
        except Exception:
            raw = ""
        tail = raw[:3000] if raw else str(exc.reason)
        return "HTTP {0}: {1}".format(exc.code, tail)

    @staticmethod
    def _is_context_limit_error(detail: str) -> bool:
        lowered = (detail or "").lower()
        return (
            "maximum context length" in lowered
            or "context length is" in lowered
            or "too many input tokens" in lowered
            or "input_tokens" in lowered
        )

    @staticmethod
    def _reduced_max_tokens(current: Any) -> int:
        try:
            cur = int(current)
        except (TypeError, ValueError):
            cur = 256
        if cur <= 64:
            return max(32, cur)
        return max(64, int(cur * 0.7))

    @staticmethod
    def _build_token_retries(base_payload: Dict[str, Any], current_tokens: int) -> list:
        retries = []
        seen = {current_tokens}
        next_tokens = current_tokens
        for _ in range(4):
            next_tokens = OpenAICompatibleModelAdapter._reduced_max_tokens(next_tokens)
            if next_tokens in seen:
                break
            seen.add(next_tokens)
            retry_payload = dict(base_payload)
            retry_payload["max_tokens"] = next_tokens
            retries.append(("reduce max_tokens to {0}".format(next_tokens), retry_payload))
            if next_tokens <= 64:
                break
        return retries

    def _openai_chat_messages(self, prompt_package: PromptPackage, force_merged: bool = False) -> list:
        """
        vLLM's OpenAI-compatible layer often requires strict alternation between user/assistant,
        and may reject a system message immediately followed by a user message.
        Default: merge system+user into a single user message (slightly different from official OpenAI,
        but more compatible with vLLM).
        For official-style split messages: OPENAI_COMPATIBLE_CHAT_MESSAGES_MODE=split
        """
        merged = (
            "[System instructions — follow strictly]\n"
            + str(prompt_package.system_prompt or "").strip()
            + "\n\n[Context and task]\n"
            + str(prompt_package.user_prompt or "").strip()
        )
        if force_merged:
            return [{"role": "user", "content": merged}]
        mode = os.getenv("OPENAI_COMPATIBLE_CHAT_MESSAGES_MODE", "merged").strip().lower()
        if mode == "split":
            return [
                {"role": "system", "content": prompt_package.system_prompt},
                {"role": "user", "content": prompt_package.user_prompt},
            ]
        return [{"role": "user", "content": merged}]

    def generate(self, prompt_package: PromptPackage) -> AdapterResponse:
        use_json_mode = os.getenv("OPENAI_COMPATIBLE_JSON_RESPONSE_FORMAT", "1").strip().lower() not in (
            "0",
            "false",
            "no",
        )
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": self._openai_chat_messages(prompt_package),
            "temperature": prompt_package.generation_config.temperature,
            "top_p": prompt_package.generation_config.top_p,
            "max_tokens": prompt_package.generation_config.max_tokens,
        }
        if use_json_mode:
            payload["response_format"] = {"type": "json_object"}

        def finish_from_raw(raw_response: Dict[str, Any]) -> AdapterResponse:
            choices = raw_response.get("choices", [])
            message_payload = choices[0].get("message", {}) if choices else {}
            response_text = str(message_payload.get("content", "")).strip()
            parsed_reply = self._parse_reply(response_text, prompt_package)
            if parsed_reply is None and response_text:
                parsed_reply = self._reply_from_plain_text(response_text, prompt_package)
            return AdapterResponse(
                adapter_name=self.adapter_name,
                model_name=self.model_name,
                raw_text=response_text,
                parsed_reply=parsed_reply,
                success=parsed_reply is not None,
                error_message=None if parsed_reply is not None else "Failed to parse model JSON output",
            )

        try:
            raw_response = self._openai_post_chat_completions(payload)
            return finish_from_raw(raw_response)
        except error.HTTPError as exc:
            detail = OpenAICompatibleModelAdapter._http_error_detail(exc)
            if exc.code == 400:
                retries = []
                payload_retry = dict(payload)
                changed = False
                if use_json_mode and "response_format" in payload_retry:
                    payload_retry.pop("response_format", None)
                    changed = True
                role_issue = (
                    "alternate" in detail.lower()
                    or "Conversation roles" in detail
                    or "user/assistant" in detail.lower()
                )
                msgs = payload_retry.get("messages") or []
                if role_issue and len(msgs) > 1:
                    payload_retry["messages"] = self._openai_chat_messages(prompt_package, force_merged=True)
                    changed = True
                if changed:
                    retries.append(("adjust messages/json", payload_retry))

                if OpenAICompatibleModelAdapter._is_context_limit_error(detail):
                    token_retry = dict(payload_retry if changed else payload)
                    cur_tokens = token_retry.get("max_tokens", prompt_package.generation_config.max_tokens)
                    try:
                        cur_tokens_int = int(cur_tokens)
                    except (TypeError, ValueError):
                        cur_tokens_int = int(prompt_package.generation_config.max_tokens)
                    if use_json_mode and "response_format" in token_retry:
                        token_retry.pop("response_format", None)
                    retries.extend(
                        OpenAICompatibleModelAdapter._build_token_retries(
                            token_retry,
                            cur_tokens_int,
                        )
                    )

                retry_errors = []
                for label, candidate in retries:
                    try:
                        raw_response = self._openai_post_chat_completions(candidate)
                        return finish_from_raw(raw_response)
                    except error.HTTPError as exc2:
                        retry_errors.append(
                            "{0} failed: {1}".format(
                                label, OpenAICompatibleModelAdapter._http_error_detail(exc2)
                            )
                        )
                if retry_errors:
                    return AdapterResponse(
                        adapter_name=self.adapter_name,
                        model_name=self.model_name,
                        raw_text="",
                        parsed_reply=None,
                        success=False,
                        error_message=(
                            "OpenAI-compatible: first request failed ({0}); retries failed: {1}"
                        ).format(detail, " | ".join(retry_errors)),
                    )
            return AdapterResponse(
                adapter_name=self.adapter_name,
                model_name=self.model_name,
                raw_text="",
                parsed_reply=None,
                success=False,
                error_message="OpenAI-compatible request failed: {0}".format(detail),
            )
        except error.URLError as exc:
            return AdapterResponse(
                adapter_name=self.adapter_name,
                model_name=self.model_name,
                raw_text="",
                parsed_reply=None,
                success=False,
                error_message="OpenAI-compatible request failed: {0}".format(exc),
            )
        except socket.timeout:
            return AdapterResponse(
                adapter_name=self.adapter_name,
                model_name=self.model_name,
                raw_text="",
                parsed_reply=None,
                success=False,
                error_message="OpenAI-compatible request timed out after {0} seconds".format(self.timeout_seconds),
            )

    def health_check(self) -> Dict[str, Any]:
        headers = {}
        if self.api_key:
            headers["Authorization"] = "Bearer {0}".format(self.api_key)
        req = request.Request(
            "{0}/models".format(self.base_url),
            headers=headers,
            method="GET",
        )
        try:
            with request.urlopen(req, timeout=10) as response:
                payload = json.loads(response.read().decode("utf-8"))
            model_names = [model.get("id", "") for model in payload.get("data", [])]
            return {
                "ok": True,
                "available_models": model_names,
                "configured_model_present": self.model_name in model_names,
                "provider": self.adapter_name,
            }
        except error.URLError as exc:
            return {
                "ok": False,
                "available_models": [],
                "configured_model_present": False,
                "provider": self.adapter_name,
                "error_message": "OpenAI-compatible health check failed: {0}".format(exc),
            }


def create_model_adapter(
    provider: str,
    model_name: str,
    ollama_base_url: str,
    ollama_timeout_seconds: int = 600,
    openai_compatible_base_url: str = "",
    openai_compatible_api_key: str = "",
    openai_compatible_timeout_seconds: int = 180,
) -> BaseModelAdapter:
    if provider == "mock":
        return MockModelAdapter()
    if provider == "ollama":
        return OllamaModelAdapter(
            base_url=ollama_base_url,
            model_name=model_name,
            timeout_seconds=ollama_timeout_seconds,
        )
    if provider == "openai_compatible":
        return OpenAICompatibleModelAdapter(
            base_url=openai_compatible_base_url,
            model_name=model_name,
            api_key=openai_compatible_api_key,
            timeout_seconds=openai_compatible_timeout_seconds,
        )
    raise ValueError("Unsupported provider: {0}".format(provider))
