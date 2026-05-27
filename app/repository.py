import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.database import get_connection
from app.schemas import CompanionMessage, SemanticSnapshot, SensorPacket


INSERT_SQL = """
INSERT INTO sensor_records (
    timestamp,
    device_id,
    source,
    battery,
    heart_rate,
    spo2,
    blood_pressure_systolic,
    blood_pressure_diastolic,
    steps,
    daily_active_minutes,
    activity_label,
    activity_duration_seconds,
    motion_intensity,
    sleep_stage,
    sleep_duration_hours,
    wrist_temperature,
    acc_x,
    acc_y,
    acc_z,
    gyro_x,
    gyro_y,
    gyro_z,
    anomaly,
    event_label,
    raw_payload
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


SELECT_LATEST_SQL = """
SELECT *
FROM sensor_records
ORDER BY id DESC
LIMIT ?
"""


SELECT_COUNT_SQL = "SELECT COUNT(*) AS total FROM sensor_records"

INSERT_SEMANTIC_SQL = """
INSERT INTO semantic_snapshots (
    timestamp,
    device_id,
    activity,
    event_label,
    physical_state,
    risk_level,
    confidence,
    prompt_trigger,
    state_summary,
    reason_codes,
    features_json,
    window_packets_json
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

SELECT_LATEST_SEMANTIC_SQL = """
SELECT *
FROM semantic_snapshots
ORDER BY id DESC
LIMIT 1
"""

SELECT_SEMANTIC_HISTORY_SQL = """
SELECT *
FROM semantic_snapshots
ORDER BY id DESC
LIMIT ?
"""

INSERT_COMPANION_MESSAGE_SQL = """
INSERT INTO companion_messages (
    created_at,
    role,
    message_type,
    content,
    source_event,
    intent,
    urgency,
    metadata_json
) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""

SELECT_COMPANION_MESSAGES_SQL = """
SELECT *
FROM companion_messages
ORDER BY id DESC
LIMIT ?
"""

DELETE_COMPANION_MESSAGES_SQL = "DELETE FROM companion_messages"
DELETE_SENSOR_RECORDS_SQL = "DELETE FROM sensor_records"
DELETE_SEMANTIC_SNAPSHOTS_SQL = "DELETE FROM semantic_snapshots"



def insert_sensor_packet(packet: SensorPacket) -> None:
    payload = packet.model_dump(mode='json')
    values = (
        payload['timestamp'],
        payload['device_id'],
        payload['source'],
        payload['battery'],
        payload['heart_rate'],
        payload['spo2'],
        payload['blood_pressure_systolic'],
        payload['blood_pressure_diastolic'],
        payload['steps'],
        payload['daily_active_minutes'],
        payload['activity_label'],
        payload['activity_duration_seconds'],
        payload['motion_intensity'],
        payload['sleep_stage'],
        payload['sleep_duration_hours'],
        payload['wrist_temperature'],
        payload['acc_x'],
        payload['acc_y'],
        payload['acc_z'],
        payload['gyro_x'],
        payload['gyro_y'],
        payload['gyro_z'],
        payload['anomaly'],
        payload['event_label'],
        json.dumps(payload, ensure_ascii=False),
    )
    with get_connection() as connection:
        connection.execute(INSERT_SQL, values)
        connection.commit()



def fetch_latest_packets(limit: int) -> List[Dict[str, Any]]:
    with get_connection() as connection:
        rows = connection.execute(SELECT_LATEST_SQL, (limit,)).fetchall()
    packets = [dict(row) for row in rows]
    packets.reverse()
    return packets


def fetch_recent_packets_for_device(device_id: str, limit: int) -> List[Dict[str, Any]]:
    query = """
    SELECT *
    FROM sensor_records
    WHERE device_id = ?
    ORDER BY id DESC
    LIMIT ?
    """
    with get_connection() as connection:
        rows = connection.execute(query, (device_id, limit)).fetchall()
    packets = [dict(row) for row in rows]
    packets.reverse()
    return packets



def fetch_total_count() -> int:
    with get_connection() as connection:
        row = connection.execute(SELECT_COUNT_SQL).fetchone()
    return int(row['total']) if row else 0


def insert_semantic_snapshot(snapshot_payload: Dict[str, Any]) -> None:
    snapshot = SemanticSnapshot(**snapshot_payload)
    payload = snapshot.model_dump(mode='json')
    values = (
        payload["timestamp"],
        payload["device_id"],
        payload["activity"],
        payload["event_label"],
        payload["physical_state"],
        payload["risk_level"],
        payload["confidence"],
        1 if payload["prompt_trigger"] else 0,
        payload["state_summary"],
        json.dumps(payload["reason_codes"], ensure_ascii=False),
        json.dumps(payload["features"], ensure_ascii=False),
        json.dumps(payload.get("window_packets") or [], ensure_ascii=False),
    )
    with get_connection() as connection:
        connection.execute(INSERT_SEMANTIC_SQL, values)
        connection.commit()


def fetch_latest_semantic_snapshot() -> Optional[Dict[str, Any]]:
    with get_connection() as connection:
        row = connection.execute(SELECT_LATEST_SEMANTIC_SQL).fetchone()
    if not row:
        return None
    return _normalize_semantic_row(dict(row))


def fetch_semantic_history(limit: int) -> List[Dict[str, Any]]:
    with get_connection() as connection:
        rows = connection.execute(SELECT_SEMANTIC_HISTORY_SQL, (limit,)).fetchall()
    snapshots = [_normalize_semantic_row(dict(row)) for row in rows]
    snapshots.reverse()
    return snapshots


def insert_companion_message(
    role: str,
    message_type: str,
    content: str,
    source_event: Optional[str] = None,
    intent: Optional[str] = None,
    urgency: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    payload = metadata or {}
    values = (
        datetime.now(timezone.utc).isoformat(),
        role,
        message_type,
        content,
        source_event,
        intent,
        urgency,
        json.dumps(payload, ensure_ascii=False),
    )
    with get_connection() as connection:
        connection.execute(INSERT_COMPANION_MESSAGE_SQL, values)
        connection.commit()


def fetch_companion_messages(limit: int) -> List[Dict[str, Any]]:
    with get_connection() as connection:
        rows = connection.execute(SELECT_COMPANION_MESSAGES_SQL, (limit,)).fetchall()
    messages = [_normalize_companion_row(dict(row)) for row in rows]
    messages.reverse()
    return messages


def clear_companion_messages() -> None:
    with get_connection() as connection:
        connection.execute(DELETE_COMPANION_MESSAGES_SQL)
        connection.commit()


def clear_all_runtime_records() -> None:
    with get_connection() as connection:
        connection.execute(DELETE_COMPANION_MESSAGES_SQL)
        connection.execute(DELETE_SEMANTIC_SNAPSHOTS_SQL)
        connection.execute(DELETE_SENSOR_RECORDS_SQL)
        connection.commit()


def clear_sensor_and_semantic_records() -> None:
    with get_connection() as connection:
        connection.execute(DELETE_SEMANTIC_SNAPSHOTS_SQL)
        connection.execute(DELETE_SENSOR_RECORDS_SQL)
        connection.commit()


def _normalize_semantic_row(row: Dict[str, Any]) -> Dict[str, Any]:
    row["prompt_trigger"] = bool(row["prompt_trigger"])
    row["reason_codes"] = json.loads(row["reason_codes"])
    row["features"] = json.loads(row["features_json"])
    row.pop("features_json", None)
    window_raw = row.pop("window_packets_json", None)
    if window_raw is not None and str(window_raw).strip():
        try:
            row["window_packets"] = json.loads(window_raw)
        except json.JSONDecodeError:
            row["window_packets"] = []
    else:
        row["window_packets"] = []
    row.pop("id", None)
    return row


def _normalize_companion_row(row: Dict[str, Any]) -> Dict[str, Any]:
    row["metadata"] = json.loads(row["metadata_json"])
    row.pop("metadata_json", None)
    return CompanionMessage(
        created_at=row["created_at"],
        role=row["role"],
        message_type=row["message_type"],
        content=row["content"],
        source_event=row["source_event"],
        intent=row["intent"],
        urgency=row["urgency"],
        metadata=row["metadata"],
    ).model_dump(mode="json")
