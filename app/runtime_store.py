import json
from pathlib import Path
from typing import Any, Dict

from app.config import DATA_DIR


RUNTIME_STORE_PATH = DATA_DIR / "runtime_store.json"


DEFAULT_RUNTIME_STORE: Dict[str, Any] = {
    "companion_policy": {},
    "simulator_workspace": {
        "profile": "resting",
        "anomaly": "none",
        "overrides": {},
        "active_preset_key": None,
    },
    "custom_presets": {},
}


def _deep_copy(data: Dict[str, Any]) -> Dict[str, Any]:
    return json.loads(json.dumps(data))


def load_runtime_store() -> Dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not RUNTIME_STORE_PATH.exists():
        return _deep_copy(DEFAULT_RUNTIME_STORE)
    try:
        payload = json.loads(RUNTIME_STORE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _deep_copy(DEFAULT_RUNTIME_STORE)

    merged = _deep_copy(DEFAULT_RUNTIME_STORE)
    for key, value in payload.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged


def save_runtime_store(store: Dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_STORE_PATH.write_text(
        json.dumps(store, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def get_companion_policy_settings() -> Dict[str, Any]:
    return load_runtime_store().get("companion_policy", {})


def save_companion_policy_settings(settings: Dict[str, Any]) -> None:
    store = load_runtime_store()
    store["companion_policy"] = dict(settings)
    save_runtime_store(store)


def get_simulator_workspace() -> Dict[str, Any]:
    return load_runtime_store().get("simulator_workspace", _deep_copy(DEFAULT_RUNTIME_STORE["simulator_workspace"]))


def save_simulator_workspace(workspace: Dict[str, Any]) -> None:
    store = load_runtime_store()
    store["simulator_workspace"] = dict(workspace)
    save_runtime_store(store)


def list_custom_presets() -> Dict[str, Any]:
    return load_runtime_store().get("custom_presets", {})


def save_custom_preset(name: str, preset_payload: Dict[str, Any]) -> Dict[str, Any]:
    store = load_runtime_store()
    presets = store.setdefault("custom_presets", {})
    presets[name] = dict(preset_payload)
    save_runtime_store(store)
    return presets[name]


def delete_custom_preset(name: str) -> None:
    store = load_runtime_store()
    presets = store.setdefault("custom_presets", {})
    presets.pop(name, None)
    save_runtime_store(store)


def reset_runtime_store(preserve_custom_presets: bool = True) -> None:
    store = _deep_copy(DEFAULT_RUNTIME_STORE)
    if preserve_custom_presets:
        store["custom_presets"] = list_custom_presets()
    save_runtime_store(store)
