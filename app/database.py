import sqlite3
from contextlib import contextmanager

from app.config import DATA_DIR, DB_PATH


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS sensor_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    device_id TEXT NOT NULL,
    source TEXT NOT NULL,
    battery INTEGER NOT NULL,
    heart_rate INTEGER NOT NULL,
    spo2 INTEGER NOT NULL,
    blood_pressure_systolic INTEGER NOT NULL,
    blood_pressure_diastolic INTEGER NOT NULL,
    steps INTEGER NOT NULL,
    daily_active_minutes INTEGER NOT NULL,
    activity_label TEXT NOT NULL,
    activity_duration_seconds INTEGER NOT NULL,
    motion_intensity REAL NOT NULL,
    sleep_stage TEXT NOT NULL,
    sleep_duration_hours REAL NOT NULL,
    wrist_temperature REAL NOT NULL,
    acc_x REAL NOT NULL,
    acc_y REAL NOT NULL,
    acc_z REAL NOT NULL,
    gyro_x REAL NOT NULL,
    gyro_y REAL NOT NULL,
    gyro_z REAL NOT NULL,
    anomaly TEXT NOT NULL,
    event_label TEXT NOT NULL,
    raw_payload TEXT NOT NULL
);
"""

CREATE_SEMANTIC_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS semantic_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    device_id TEXT NOT NULL,
    activity TEXT NOT NULL,
    event_label TEXT NOT NULL,
    physical_state TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    confidence REAL NOT NULL,
    prompt_trigger INTEGER NOT NULL,
    state_summary TEXT NOT NULL,
    reason_codes TEXT NOT NULL,
    features_json TEXT NOT NULL
);
"""

CREATE_COMPANION_MESSAGES_SQL = """
CREATE TABLE IF NOT EXISTS companion_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    role TEXT NOT NULL,
    message_type TEXT NOT NULL,
    content TEXT NOT NULL,
    source_event TEXT,
    intent TEXT,
    urgency TEXT,
    metadata_json TEXT NOT NULL
);
"""


def _ensure_semantic_window_column(connection: sqlite3.Connection) -> None:
    rows = connection.execute("PRAGMA table_info(semantic_snapshots)").fetchall()
    columns = {row[1] for row in rows}
    if "window_packets_json" not in columns:
        connection.execute(
            "ALTER TABLE semantic_snapshots ADD COLUMN window_packets_json TEXT NOT NULL DEFAULT '[]'"
        )


def initialize_database() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(CREATE_TABLE_SQL)
        connection.execute(CREATE_SEMANTIC_TABLE_SQL)
        connection.execute(CREATE_COMPANION_MESSAGES_SQL)
        _ensure_semantic_window_column(connection)
        connection.commit()


@contextmanager
def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()
