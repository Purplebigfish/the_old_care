from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class SensorPacket(BaseModel):
    device_id: str = Field(default='simulator_band_001', min_length=1)
    timestamp: datetime
    source: Literal['simulator'] = 'simulator'
    battery: int = Field(ge=0, le=100)
    heart_rate: int = Field(ge=20, le=220)
    spo2: int = Field(ge=50, le=100)
    blood_pressure_systolic: int = Field(ge=70, le=220)
    blood_pressure_diastolic: int = Field(ge=40, le=140)
    steps: int = Field(ge=0)
    daily_active_minutes: int = Field(ge=0)
    activity_label: str
    activity_duration_seconds: int = Field(ge=0)
    motion_intensity: float = Field(ge=0.0, le=1.0)
    sleep_stage: str
    sleep_duration_hours: float = Field(ge=0.0, le=24.0)
    wrist_temperature: float = Field(ge=20.0, le=45.0)
    acc_x: float
    acc_y: float
    acc_z: float
    gyro_x: float
    gyro_y: float
    gyro_z: float
    anomaly: str = 'none'
    event_label: str = 'none'


class SemanticFeatures(BaseModel):
    window_size: int
    heart_rate_current: int
    heart_rate_mean: float
    heart_rate_std: float
    heart_rate_delta: float
    heart_rate_baseline: float
    spo2_current: int
    spo2_mean: float
    blood_pressure_systolic_mean: float
    motion_mean: float
    motion_max: float
    motion_std: float
    step_delta: int
    acc_magnitude_mean: float
    acc_magnitude_peak: float
    gyro_magnitude_mean: float
    gyro_magnitude_peak: float
    wrist_temperature_mean: float
    low_motion_duration_seconds: int
    sleep_duration_seconds: int
    latest_activity_label: str
    latest_sleep_stage: str
    latest_anomaly: str
    latest_sensor_event: str


class SemanticSnapshot(BaseModel):
    timestamp: datetime
    device_id: str
    activity: str
    event_label: str
    physical_state: str
    risk_level: str
    confidence: float
    prompt_trigger: bool
    state_summary: str
    reason_codes: List[str]
    features: Dict[str, object]
    window_packets: List[Dict[str, object]] = Field(default_factory=list)


class SimulatorControlRequest(BaseModel):
    profile: str = "resting"
    anomaly: str = "none"


class SimulatorManualOverrides(BaseModel):
    battery: Optional[int] = Field(default=None, ge=0, le=100)
    heart_rate: Optional[int] = Field(default=None, ge=20, le=220)
    spo2: Optional[int] = Field(default=None, ge=50, le=100)
    blood_pressure_systolic: Optional[int] = Field(default=None, ge=70, le=220)
    blood_pressure_diastolic: Optional[int] = Field(default=None, ge=40, le=140)
    steps: Optional[int] = Field(default=None, ge=0)
    daily_active_minutes: Optional[int] = Field(default=None, ge=0)
    motion_intensity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    wrist_temperature: Optional[float] = Field(default=None, ge=20.0, le=45.0)
    activity_duration_seconds: Optional[int] = Field(default=None, ge=0)
    sleep_duration_hours: Optional[float] = Field(default=None, ge=0.0, le=24.0)
    acc_x: Optional[float] = None
    acc_y: Optional[float] = None
    acc_z: Optional[float] = None
    gyro_x: Optional[float] = None
    gyro_y: Optional[float] = None
    gyro_z: Optional[float] = None
    activity_label: Optional[str] = None
    sleep_stage: Optional[str] = None
    anomaly: Optional[str] = None
    event_label: Optional[str] = None


class SimulatorInjectRequest(BaseModel):
    profile: Optional[str] = None
    anomaly: Optional[str] = None
    count: int = Field(default=1, ge=1, le=200)
    overrides: Optional[SimulatorManualOverrides] = None
    # When true (e.g. active scene preset in UI), each injected packet uses bounded random noise on numeric overrides.
    scenario_jitter: bool = False


class SimulatorPresetPayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    profile: str = "resting"
    anomaly: str = "none"
    overrides: SimulatorManualOverrides = Field(default_factory=SimulatorManualOverrides)


class SimulatorWorkspaceState(BaseModel):
    profile: str = "resting"
    anomaly: str = "none"
    overrides: SimulatorManualOverrides = Field(default_factory=SimulatorManualOverrides)
    active_preset_key: Optional[str] = None


class CompanionMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=1500)


class CompanionProactiveAction(BaseModel):
    action: Literal["mark_read", "remind_later"]


class CompanionPolicySettings(BaseModel):
    inactivity_trigger_seconds: int = Field(default=120, ge=30, le=7200)
    minimum_confidence: float = Field(default=0.65, ge=0.0, le=1.0)
    inactivity_cooldown_seconds: int = Field(default=600, ge=30, le=86400)
    warning_cooldown_seconds: int = Field(default=300, ge=30, le=86400)
    high_risk_cooldown_seconds: int = Field(default=120, ge=30, le=86400)
    remind_later_seconds: int = Field(default=900, ge=30, le=86400)
    proactive_style_hint: Literal["natural", "warm", "concise", "direct"] = "natural"


class CompanionMessage(BaseModel):
    created_at: datetime
    role: Literal["user", "assistant", "system"]
    message_type: Literal["user_message", "proactive_check_in", "assistant_reply", "system_notice"]
    content: str
    source_event: Optional[str] = None
    intent: Optional[str] = None
    urgency: Optional[str] = None
    metadata: Dict[str, object] = Field(default_factory=dict)
