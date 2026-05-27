from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class UserProfile(BaseModel):
    user_id: str = "default_elderly_user"
    preferred_name: str = ""
    age_group: str = "older_adult"
    language: str = "en"
    relationship_style: str = "warm family-like companion"
    tone_preference: str = "gentle and respectful"
    communication_preferences: List[str] = Field(
        default_factory=lambda: [
            "keep responses concise",
            "avoid sounding robotic",
            "do not use medical jargon unless necessary",
        ]
    )
    health_notes: List[str] = Field(default_factory=list)


class SemanticContext(BaseModel):
    model_config = ConfigDict(extra="ignore")

    timestamp: str
    device_id: str
    activity: str
    event_label: str
    physical_state: str
    risk_level: str
    confidence: float
    prompt_trigger: bool
    state_summary: str
    reason_codes: List[str] = Field(default_factory=list)
    features: Dict[str, Any] = Field(default_factory=dict)
    window_packets: List[Dict[str, Any]] = Field(default_factory=list)


class GenerationConfig(BaseModel):
    temperature: float = 0.4
    top_p: float = 0.9
    max_tokens: int = 256
    output_language: str = "en"


class CompanionReply(BaseModel):
    reply_text: str
    tone: Literal["gentle", "reassuring", "encouraging", "urgent"]
    intent: Literal[
        "check_in",
        "encourage_movement",
        "offer_hydration",
        "offer_rest",
        "comfort_user",
        "escalate_support",
    ]
    urgency: Literal["low", "medium", "high"]
    should_speak: bool = True
    follow_up_question: Optional[str] = None
    safety_note: Optional[str] = None


class PromptPackage(BaseModel):
    protocol_version: str = "phase3.v1"
    system_prompt: str
    user_prompt: str
    output_schema: Dict[str, Any]
    semantic_context: SemanticContext
    user_profile: UserProfile
    generation_config: GenerationConfig


class AdapterResponse(BaseModel):
    adapter_name: str
    model_name: str
    raw_text: str
    parsed_reply: Optional[CompanionReply] = None
    success: bool = True
    error_message: Optional[str] = None
