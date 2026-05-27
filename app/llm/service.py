from typing import Any, Dict

from app.config import COMPANION_LLM_MAX_OUTPUT_TOKENS
from app.llm.adapters import create_model_adapter
from app.llm.prompt_builder import CompanionPromptBuilder
from app.llm.types import AdapterResponse, GenerationConfig, PromptPackage, UserProfile


class CompanionLLMService:
    def __init__(
        self,
        provider: str,
        model_name: str,
        ollama_base_url: str,
        ollama_timeout_seconds: int,
        openai_compatible_base_url: str,
        openai_compatible_api_key: str,
        openai_compatible_timeout_seconds: int,
    ) -> None:
        self.provider = provider
        self.model_name = model_name
        self.ollama_base_url = ollama_base_url
        self.ollama_timeout_seconds = ollama_timeout_seconds
        self.openai_compatible_base_url = openai_compatible_base_url
        self.openai_compatible_api_key = openai_compatible_api_key
        self.openai_compatible_timeout_seconds = openai_compatible_timeout_seconds
        self.prompt_builder = CompanionPromptBuilder()

    def _default_generation_config(self) -> GenerationConfig:
        max_tokens = int(COMPANION_LLM_MAX_OUTPUT_TOKENS)
        if self.provider == "openai_compatible" and "biomistral" in str(self.model_name or "").lower():
            max_tokens = min(max_tokens, 128)
        return GenerationConfig(max_tokens=max_tokens)

    def build_prompt_package(
        self,
        semantic_snapshot: Dict[str, Any],
        recent_messages: Any = None,
        style_hint: str = "natural",
    ) -> PromptPackage:
        return self.prompt_builder.build_prompt_package(
            semantic_snapshot=semantic_snapshot,
            recent_messages=recent_messages,
            style_hint=style_hint,
            user_profile=UserProfile(),
            generation_config=self._default_generation_config(),
        )

    def generate_reply(
        self,
        semantic_snapshot: Dict[str, Any],
        recent_messages: Any = None,
        style_hint: str = "natural",
    ) -> AdapterResponse:
        prompt_package = self.build_prompt_package(
            semantic_snapshot,
            recent_messages=recent_messages,
            style_hint=style_hint,
        )
        adapter = create_model_adapter(
            provider=self.provider,
            model_name=self.model_name,
            ollama_base_url=self.ollama_base_url,
            ollama_timeout_seconds=self.ollama_timeout_seconds,
            openai_compatible_base_url=self.openai_compatible_base_url,
            openai_compatible_api_key=self.openai_compatible_api_key,
            openai_compatible_timeout_seconds=self.openai_compatible_timeout_seconds,
        )
        return adapter.generate(prompt_package)

    def generate_chat_reply(
        self,
        semantic_snapshot: Dict[str, Any],
        user_message: str,
        conversation_history: Any,
    ) -> AdapterResponse:
        prompt_package = self.prompt_builder.build_chat_prompt_package(
            semantic_snapshot=semantic_snapshot,
            user_message=user_message,
            conversation_history=conversation_history,
            user_profile=UserProfile(),
            generation_config=self._default_generation_config(),
        )
        adapter = create_model_adapter(
            provider=self.provider,
            model_name=self.model_name,
            ollama_base_url=self.ollama_base_url,
            ollama_timeout_seconds=self.ollama_timeout_seconds,
            openai_compatible_base_url=self.openai_compatible_base_url,
            openai_compatible_api_key=self.openai_compatible_api_key,
            openai_compatible_timeout_seconds=self.openai_compatible_timeout_seconds,
        )
        return adapter.generate(prompt_package)

    def health_check(self) -> Dict[str, Any]:
        adapter = create_model_adapter(
            provider=self.provider,
            model_name=self.model_name,
            ollama_base_url=self.ollama_base_url,
            ollama_timeout_seconds=self.ollama_timeout_seconds,
            openai_compatible_base_url=self.openai_compatible_base_url,
            openai_compatible_api_key=self.openai_compatible_api_key,
            openai_compatible_timeout_seconds=self.openai_compatible_timeout_seconds,
        )
        return adapter.health_check()
