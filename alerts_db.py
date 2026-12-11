import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "monitor.db"


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_alerts_table(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                source TEXT NOT NULL,
                metric TEXT NOT NULL,
                threshold_value REAL NOT NULL,
                observed_value REAL NOT NULL,
                message TEXT NOT NULL,
                ack_status TEXT NOT NULL DEFAULT 'UNACKNOWLEDGED',
                acknowledged_at TEXT
            )
            """
        )
        # Ensure ack_status and acknowledged_at exist even on pre-existing alerts tables
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(alerts)").fetchall()
        }
        if "ack_status" not in cols:
            conn.execute(
                "ALTER TABLE alerts ADD COLUMN ack_status TEXT NOT NULL DEFAULT 'UNACKNOWLEDGED'"
            )
        if "acknowledged_at" not in cols:
            conn.execute("ALTER TABLE alerts ADD COLUMN acknowledged_at TEXT")
        conn.execute(
            "UPDATE alerts SET ack_status = 'UNACKNOWLEDGED' WHERE ack_status IS NULL OR ack_status = ''"
        )
        conn.commit()


def log_threshold_breach(
    source: str,
    metric: str,
    threshold_value: float,
    observed_value: float,
    message: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> int:
    init_alerts_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO alerts (
                source, metric, threshold_value, observed_value, message, ack_status
            )
            VALUES (?, ?, ?, ?, ?, 'UNACKNOWLEDGED')
            """,
            (source, metric, float(threshold_value), float(observed_value), message),
        )
        conn.commit()
        return int(cur.lastrowid)


def acknowledge_alert(
    alert_id: int,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> bool:
    init_alerts_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE alerts
            SET ack_status = 'ACKNOWLEDGED',
                acknowledged_at = datetime('now')
            WHERE id = ?
            """,
            (int(alert_id),),
        )
        conn.commit()
        return cur.rowcount > 0


def list_alerts(
    limit: int = 100,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    init_alerts_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            SELECT
                id, created_at, source, metric, threshold_value,
                observed_value, message, ack_status, acknowledged_at
            FROM alerts
            ORDER BY id DESC
            LIMIT ?
            """,
            (int(limit),),
        )
        return [dict(row) for row in cur.fetchall()]
