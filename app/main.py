from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import (
    BASE_DIR,
    DEFAULT_HISTORY_LIMIT,
    LLM_MODEL_NAME,
    LLM_PROVIDER,
    OLLAMA_BASE_URL,
    OLLAMA_TIMEOUT_SECONDS,
    OPENAI_COMPATIBLE_API_KEY,
    OPENAI_COMPATIBLE_BASE_URL,
    OPENAI_COMPATIBLE_TIMEOUT_SECONDS,
    SEMANTIC_WINDOW_SIZE,
)
from app.database import initialize_database
from app.email_notify import maybe_send_health_alert_email
from app.companion_manager import CompanionManager
from app.llm.service import CompanionLLMService
from app.repository import (
    clear_all_runtime_records,
    clear_sensor_and_semantic_records,
    fetch_latest_packets,
    fetch_latest_semantic_snapshot,
    fetch_recent_packets_for_device,
    fetch_semantic_history,
    fetch_total_count,
    insert_semantic_snapshot,
    insert_sensor_packet,
)
from app.runtime_store import (
    delete_custom_preset,
    get_simulator_workspace,
    list_custom_presets,
    reset_runtime_store,
    save_custom_preset,
    save_simulator_workspace,
)
from app.semantic_engine import SemanticTranslationEngine
from app.simulator_control import SimulatorControlService
from app.simulator_jitter import apply_scenario_jitter
from app.schemas import (
    CompanionMessageCreate,
    CompanionPolicySettings,
    CompanionProactiveAction,
    SensorPacket,
    SimulatorControlRequest,
    SimulatorInjectRequest,
    SimulatorPresetPayload,
    SimulatorWorkspaceState,
)
from simulator.scenarios import ANOMALIES, PROFILES, SimulatorEngine


app = FastAPI(title='Elderly Companion Phase 1')
app.mount('/static', StaticFiles(directory=BASE_DIR / 'static'), name='static')
templates = Jinja2Templates(directory=str(BASE_DIR / 'templates'))
semantic_engine = SemanticTranslationEngine()
simulator_control = SimulatorControlService()
companion_llm_service = CompanionLLMService(
    provider=LLM_PROVIDER,
    model_name=LLM_MODEL_NAME,
    ollama_base_url=OLLAMA_BASE_URL,
    ollama_timeout_seconds=OLLAMA_TIMEOUT_SECONDS,
    openai_compatible_base_url=OPENAI_COMPATIBLE_BASE_URL,
    openai_compatible_api_key=OPENAI_COMPATIBLE_API_KEY,
    openai_compatible_timeout_seconds=OPENAI_COMPATIBLE_TIMEOUT_SECONDS,
)
companion_manager = CompanionManager(companion_llm_service)


@app.on_event('startup')
def startup_event() -> None:
    initialize_database()
    workspace = get_simulator_workspace()
    simulator_control.configure(
        str(workspace.get("profile", "resting")),
        str(workspace.get("anomaly", "none")),
    )


@app.get('/', response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse('index.html', {'request': request})


@app.get('/companion', response_class=HTMLResponse)
def companion_page(request: Request):
    return templates.TemplateResponse('companion.html', {'request': request})


@app.get('/simulator-visualization', response_class=HTMLResponse)
def simulator_visualization(request: Request):
    return templates.TemplateResponse(
        'simulator_visualization.html',
        {
            'request': request,
            'profiles': PROFILES,
            'anomalies': ANOMALIES,
        },
    )


@app.post('/api/ingest')
def ingest(packet: SensorPacket):
    return process_sensor_packet(packet)


@app.post('/api/simulator/control/configure')
def configure_simulator(payload: SimulatorControlRequest):
    status = simulator_control.configure(payload.profile, payload.anomaly)
    persist_simulator_workspace(
        profile=payload.profile,
        anomaly=payload.anomaly,
        active_preset_key=None,
    )
    preview_engine = SimulatorEngine(device_id="preview_band")
    preview_engine.set_profile(payload.profile)
    preview_engine.set_anomaly(payload.anomaly)
    preview_packet = preview_engine.next_packet()
    return {
        "status": "configured",
        "simulator": status,
        "preview": preview_packet,
        "highlights": build_preview_highlights(preview_packet),
    }


@app.post('/api/simulator/control/reset')
def reset_simulator():
    persist_simulator_workspace(
        profile="resting",
        anomaly="none",
        overrides={},
        active_preset_key=None,
    )
    return {
        "status": "reset",
        "simulator": simulator_control.reset(),
    }


@app.get('/api/simulator/control/state')
def simulator_control_state():
    return {
        "simulator": simulator_control.get_status(),
        "workspace": get_simulator_workspace(),
    }


@app.post('/api/simulator/inject')
def simulator_inject(payload: SimulatorInjectRequest):
    if payload.profile is not None or payload.anomaly is not None:
        simulator_control.configure(
            payload.profile or simulator_control.current_profile,
            payload.anomaly or simulator_control.current_anomaly,
        )
    packets = simulator_control.generate_packets(payload.count)
    previous_packet = {
        "steps": simulator_control.engine.state.step_count,
        "daily_active_minutes": simulator_control.engine.state.active_minutes,
    }
    if payload.overrides is not None:
        base_overrides = payload.overrides.model_dump(mode="json")
        workspace = get_simulator_workspace()
        use_jitter = bool(payload.scenario_jitter) or bool(workspace.get("active_preset_key"))
        patched_packets = []
        for packet in packets:
            effective_overrides = apply_scenario_jitter(base_overrides) if use_jitter else base_overrides
            patched = apply_simulator_overrides(packet, effective_overrides, previous_packet=previous_packet)
            patched_packets.append(patched)
            previous_packet = patched
        packets = patched_packets
        persist_simulator_workspace(
            profile=payload.profile or simulator_control.current_profile,
            anomaly=payload.anomaly or simulator_control.current_anomaly,
            overrides=base_overrides,
        )
    else:
        patched_packets = []
        for packet in packets:
            patched = _enforce_realistic_daily_counters(dict(packet), previous_packet=previous_packet)
            patched_packets.append(patched)
            previous_packet = patched
        packets = patched_packets
    if packets:
        latest = packets[-1]
        # Keep simulator engine counters aligned with emitted packets for next inject call continuity.
        simulator_control.engine.state.step_count = max(
            simulator_control.engine.state.step_count,
            int(latest.get("steps", simulator_control.engine.state.step_count)),
        )
        simulator_control.engine.state.active_minutes = max(
            simulator_control.engine.state.active_minutes,
            int(latest.get("daily_active_minutes", simulator_control.engine.state.active_minutes)),
        )
    results = [process_sensor_packet(SensorPacket(**packet)) for packet in packets]
    latest_result = results[-1]
    return {
        "status": "ok",
        "simulator": simulator_control.get_status(),
        "injected_count": len(results),
        "latest_packet": packets[-1],
        "latest_result": latest_result,
    }


def process_sensor_packet(packet: SensorPacket):
    insert_sensor_packet(packet)
    packet_window = fetch_recent_packets_for_device(packet.device_id, SEMANTIC_WINDOW_SIZE)
    previous_state = fetch_latest_semantic_snapshot()
    semantic_state = semantic_engine.build_semantic_state(packet_window, previous_state)
    insert_semantic_snapshot(semantic_state)
    maybe_send_health_alert_email(semantic_state)
    return {
        'status': 'ok',
        'message': 'packet stored',
        'event_label': packet.event_label,
        'anomaly': packet.anomaly,
        'semantic_state': semantic_state,
    }


def _enforce_realistic_daily_counters(packet, previous_packet=None):
    prior = previous_packet or packet
    prev_steps = max(0, int(prior.get("steps", 0) or 0))
    curr_steps = max(0, int(packet.get("steps", prev_steps) or prev_steps))
    if curr_steps < prev_steps:
        curr_steps = prev_steps

    activity = str(packet.get("activity_label", "resting") or "resting")
    if activity == "walking":
        target = prev_steps + 2
        curr_steps = target if curr_steps < target else curr_steps
    elif activity in ("sleeping", "post_fall_stillness", "falling"):
        curr_steps = prev_steps
    else:
        # Resting / other quiet states: keep stable (no random growth).
        curr_steps = prev_steps

    prev_active = max(0, int(prior.get("daily_active_minutes", 0) or 0))
    curr_active = max(0, int(packet.get("daily_active_minutes", prev_active) or prev_active))
    if curr_active < prev_active:
        curr_active = prev_active
    duration = max(0, int(packet.get("activity_duration_seconds", 0) or 0))
    if activity == "walking" and duration > 0 and duration % 60 == 0 and curr_active <= prev_active:
        curr_active = prev_active + 1
    if activity in ("sleeping", "post_fall_stillness") and curr_active > prev_active:
        curr_active = prev_active

    packet["steps"] = curr_steps
    packet["daily_active_minutes"] = curr_active
    return packet


def apply_simulator_overrides(packet, overrides, previous_packet=None):
    normalized = {key: value for key, value in overrides.items() if value is not None}
    if not normalized:
        return _enforce_realistic_daily_counters(dict(packet), previous_packet=previous_packet)

    merged = dict(packet)
    merged.update(normalized)

    # Keep blood pressure internally consistent when only one value is overridden.
    if "blood_pressure_systolic" in normalized and "blood_pressure_diastolic" not in normalized:
        merged["blood_pressure_diastolic"] = min(int(merged["blood_pressure_systolic"]) - 20, int(packet["blood_pressure_diastolic"]))
    if "blood_pressure_diastolic" in normalized and "blood_pressure_systolic" not in normalized:
        merged["blood_pressure_systolic"] = max(int(merged["blood_pressure_diastolic"]) + 20, int(packet["blood_pressure_systolic"]))

    if str(merged.get("sleep_stage", "awake")) != "awake":
        merged["activity_label"] = str(merged.get("activity_label") or "sleeping")
        merged["sleep_duration_hours"] = max(float(merged.get("sleep_duration_hours", 0.0)), 0.25)
        merged["motion_intensity"] = min(float(merged.get("motion_intensity", 0.05)), 0.08)

    if str(merged.get("activity_label", "")) == "sleeping" and "sleep_stage" not in normalized:
        merged["sleep_stage"] = "light_sleep"
        merged["sleep_duration_hours"] = max(float(merged.get("sleep_duration_hours", 0.0)), 0.25)

    if str(merged.get("activity_label", "")) in ("walking", "resting", "falling", "post_fall_stillness") and "sleep_stage" not in normalized:
        merged["sleep_stage"] = "awake"
    if str(merged.get("activity_label", "")) != "sleeping" and "sleep_duration_hours" not in normalized:
        merged["sleep_duration_hours"] = float(merged.get("sleep_duration_hours", 0.0)) if str(merged.get("sleep_stage", "awake")) != "awake" else 0.0

    if merged.get("steps") is not None:
        merged["steps"] = max(0, int(merged["steps"]))
    if merged.get("daily_active_minutes") is not None:
        merged["daily_active_minutes"] = max(0, int(merged["daily_active_minutes"]))
    if merged.get("activity_duration_seconds") is not None:
        merged["activity_duration_seconds"] = max(0, int(merged["activity_duration_seconds"]))
    if merged.get("battery") is not None:
        merged["battery"] = max(0, min(100, int(merged["battery"])))

    if str(merged.get("anomaly", "none")) == "fall" and "event_label" not in normalized:
        merged["event_label"] = "fall_detected"
        merged["activity_label"] = "falling"
        merged["motion_intensity"] = max(float(merged.get("motion_intensity", 0.9)), 0.85)
    if str(merged.get("anomaly", "none")) == "tachycardia" and "event_label" not in normalized:
        merged["event_label"] = "heart_rate_warning"
    if str(merged.get("anomaly", "none")) == "bradycardia" and "event_label" not in normalized:
        merged["event_label"] = "heart_rate_warning"
    if str(merged.get("anomaly", "none")) == "low_spo2" and "event_label" not in normalized:
        merged["event_label"] = "spo2_warning"
    if str(merged.get("anomaly", "none")) == "none" and "event_label" not in normalized:
        merged["event_label"] = str(merged.get("event_label", "none") or "none")

    merged = _enforce_realistic_daily_counters(merged, previous_packet=previous_packet)
    return merged


@app.get('/api/dashboard')
def dashboard(limit: int = DEFAULT_HISTORY_LIMIT):
    packets = fetch_latest_packets(limit)
    latest = packets[-1] if packets else None
    semantic_history = fetch_semantic_history(limit)
    return {
        'latest': latest,
        'history': packets,
        'record_count': fetch_total_count(),
        'semantic_latest': semantic_history[-1] if semantic_history else None,
        'semantic_history': semantic_history,
    }


@app.get('/api/simulator/options')
def simulator_options():
    return {
        'profiles': list(PROFILES),
        'anomalies': list(ANOMALIES),
    }


@app.get('/api/simulator/preview')
def simulator_preview(
    profile: str = Query(default='resting'),
    anomaly: str = Query(default='none'),
):
    engine = SimulatorEngine(device_id='preview_band')
    engine.set_profile(profile)
    engine.set_anomaly(anomaly)
    packet = engine.next_packet()
    return {
        'profile': profile,
        'anomaly': anomaly,
        'flow': [
            'Select the baseline profile',
            'Generate baseline vital sign and motion values',
            'Apply the selected anomaly pattern',
            'Attach device_id, timestamp, and source fields',
            'Return the final JSON packet',
        ],
        'highlights': build_preview_highlights(packet),
        'packet': packet,
    }


@app.post('/api/simulator/preview-manual')
def simulator_preview_manual(payload: SimulatorInjectRequest):
    engine = SimulatorEngine(device_id='preview_band')
    engine.set_profile(payload.profile or 'resting')
    engine.set_anomaly(payload.anomaly or 'none')
    packet = engine.next_packet()
    if payload.overrides is not None:
        packet = apply_simulator_overrides(packet, payload.overrides.model_dump(mode="json"))
    return {
        'profile': payload.profile or 'resting',
        'anomaly': payload.anomaly or 'none',
        'flow': [
            'Select the baseline profile',
            'Generate baseline vital sign and motion values',
            'Adjust key physiological values with manual controls',
            'Attach device_id, timestamp, and source fields',
            'Return the final JSON packet',
        ],
        'highlights': build_preview_highlights(packet),
        'packet': packet,
    }


@app.get('/api/simulator/presets')
def simulator_presets():
    return {
        "custom_presets": list_custom_presets(),
    }


@app.post('/api/simulator/presets')
def simulator_preset_save(payload: SimulatorPresetPayload):
    preset_record = {
        "profile": payload.profile,
        "anomaly": payload.anomaly,
        "overrides": payload.overrides.model_dump(mode="json"),
    }
    saved = save_custom_preset(payload.name, preset_record)
    return {
        "status": "ok",
        "name": payload.name,
        "preset": saved,
        "custom_presets": list_custom_presets(),
    }


@app.delete('/api/simulator/presets/{preset_name}')
def simulator_preset_delete(preset_name: str):
    delete_custom_preset(preset_name)
    return {
        "status": "ok",
        "custom_presets": list_custom_presets(),
    }


@app.post('/api/simulator/workspace')
def simulator_workspace_update(payload: SimulatorWorkspaceState):
    workspace = payload.model_dump(mode="json")
    save_simulator_workspace(workspace)
    return {
        "status": "ok",
        "workspace": get_simulator_workspace(),
    }


@app.post('/api/demo/reset')
def demo_reset():
    simulator_control.reset()
    clear_all_runtime_records()
    reset_runtime_store()
    companion_manager.clear_history()
    policy_settings = companion_manager.reset_policy_settings()
    persist_simulator_workspace(
        profile="resting",
        anomaly="none",
        overrides={},
        active_preset_key=None,
    )
    return {
        "status": "ok",
        "simulator": simulator_control.get_status(),
        "policy_settings": policy_settings,
        "workspace": get_simulator_workspace(),
    }


@app.post('/api/system/reset-data-state')
def reset_data_state():
    simulator_control.reset()
    clear_sensor_and_semantic_records()
    companion_manager.reset_trigger_state()
    persist_simulator_workspace(
        profile="resting",
        anomaly="none",
        overrides={},
        active_preset_key=None,
    )
    return {
        "status": "ok",
        "simulator": simulator_control.get_status(),
        "semantic_latest": fetch_latest_semantic_snapshot(),
        "trigger_state": companion_manager.get_session_state().get("trigger_state"),
    }


@app.get('/api/semantic/latest')
def semantic_latest():
    return {
        'semantic_latest': fetch_latest_semantic_snapshot(),
    }


@app.get('/api/semantic/history')
def semantic_history(limit: int = DEFAULT_HISTORY_LIMIT):
    return {
        'semantic_history': fetch_semantic_history(limit),
    }


@app.get('/api/llm/protocol')
def llm_protocol():
    return {
        "provider": companion_llm_service.provider,
        "model_name": companion_llm_service.model_name,
        "ollama_base_url": companion_llm_service.ollama_base_url,
        "openai_compatible_base_url": companion_llm_service.openai_compatible_base_url,
        "input_contract": {
            "semantic_context_fields": [
                "timestamp",
                "device_id",
                "activity",
                "event_label",
                "physical_state",
                "risk_level",
                "confidence",
                "prompt_trigger",
                "state_summary",
                "reason_codes",
                "features",
                "window_packets",
            ],
            "user_profile_fields": [
                "user_id",
                "preferred_name",
                "age_group",
                "language",
                "relationship_style",
                "tone_preference",
                "communication_preferences",
                "health_notes",
            ],
        },
        "output_contract": {
            "fields": [
                "reply_text",
                "tone",
                "intent",
                "urgency",
                "should_speak",
                "follow_up_question",
                "safety_note",
            ]
        },
    }


@app.get('/api/llm/health')
def llm_health():
    return {
        "provider": companion_llm_service.provider,
        "model_name": companion_llm_service.model_name,
        "health": companion_llm_service.health_check(),
    }


@app.get('/api/llm/preview')
def llm_preview():
    semantic_snapshot = fetch_latest_semantic_snapshot()
    if not semantic_snapshot:
        return {
            "status": "no_semantic_snapshot",
            "message": "No semantic snapshot is available yet. Inject simulator data first.",
        }
    prompt_package = companion_llm_service.build_prompt_package(semantic_snapshot)
    return {
        "status": "ok",
        "provider": companion_llm_service.provider,
        "model_name": companion_llm_service.model_name,
        "prompt_package": prompt_package.model_dump(mode="json"),
    }


@app.get('/api/companion/session')
def companion_session():
    return companion_manager.get_session_state()


@app.get('/api/companion/policy')
def companion_policy():
    return {
        "policy_settings": companion_manager.get_policy_settings(),
    }


@app.post('/api/companion/policy')
def companion_policy_update(payload: CompanionPolicySettings):
    return companion_manager.update_policy_settings(payload.model_dump(mode="json"))


@app.post('/api/companion/clear')
def companion_clear():
    return companion_manager.clear_history()


@app.post('/api/companion/proactive-check')
def companion_proactive_check():
    return companion_manager.maybe_trigger_proactive_message(fetch_latest_semantic_snapshot())


@app.post('/api/companion/proactive-action')
def companion_proactive_action(payload: CompanionProactiveAction):
    return companion_manager.apply_proactive_action(payload.action, fetch_latest_semantic_snapshot())


@app.post('/api/companion/message')
def companion_message(payload: CompanionMessageCreate):
    return companion_manager.handle_user_message(payload.content)


@app.post('/api/llm/generate')
def llm_generate():
    semantic_snapshot = fetch_latest_semantic_snapshot()
    if not semantic_snapshot:
        return {
            "status": "no_semantic_snapshot",
            "message": "No semantic snapshot is available yet. Inject simulator data first.",
        }
    response = companion_llm_service.generate_reply(semantic_snapshot)
    return {
        "status": "ok" if response.success else "error",
        "provider": companion_llm_service.provider,
        "model_name": companion_llm_service.model_name,
        "adapter_response": response.model_dump(mode="json"),
    }


def build_preview_highlights(packet):
    return [
        {
            'label': 'Current Activity',
            'value': packet['activity_label'],
        },
        {
            'label': 'Heart Rate',
            'value': '{0} bpm'.format(packet['heart_rate']),
        },
        {
            'label': 'SpO2',
            'value': '{0} %'.format(packet['spo2']),
        },
        {
            'label': 'Blood Pressure',
            'value': '{0}/{1} mmHg'.format(
                packet['blood_pressure_systolic'],
                packet['blood_pressure_diastolic'],
            ),
        },
        {
            'label': 'Motion Intensity',
            'value': str(packet['motion_intensity']),
        },
        {
            'label': 'Anomaly',
            'value': packet['anomaly'],
        },
        {
            'label': 'Event Label',
            'value': packet['event_label'],
        },
    ]


def persist_simulator_workspace(
    profile: str,
    anomaly: str,
    overrides=None,
    active_preset_key=None,
):
    existing = get_simulator_workspace()
    save_simulator_workspace(
        {
            "profile": profile,
            "anomaly": anomaly,
            "overrides": overrides if overrides is not None else existing.get("overrides", {}),
            "active_preset_key": active_preset_key if active_preset_key is not None else existing.get("active_preset_key"),
        }
    )
