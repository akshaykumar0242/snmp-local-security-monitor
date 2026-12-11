import sqlite3
from datetime import datetime, timezone

DB_PATH = "monitor.db"


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_traffic_db(db_path: str = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS network_traffic (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                interface TEXT NOT NULL,
                rx_kbps REAL NOT NULL,
                tx_kbps REAL NOT NULL,
                rx_bytes INTEGER NOT NULL,
                tx_bytes INTEGER NOT NULL,
                status TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_traffic_measurement(
    interface: str,
    rx_kbps: float,
    tx_kbps: float,
    rx_bytes: int,
    tx_bytes: int,
    status: str = "ok",
    db_path: str = DB_PATH,
) -> dict:
    init_traffic_db(db_path)
    recorded_at = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO network_traffic (
                interface, rx_kbps, tx_kbps, rx_bytes, tx_bytes, status, recorded_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                interface,
                round(rx_kbps, 2),
                round(tx_kbps, 2),
                rx_bytes,
                tx_bytes,
                status,
                recorded_at,
            ),
        )
        conn.commit()
        row_id = cursor.lastrowid

    return {
        "id": row_id,
        "interface": interface,
        "rx_kbps": round(rx_kbps, 2),
        "tx_kbps": round(tx_kbps, 2),
        "rx_bytes": rx_bytes,
        "tx_bytes": tx_bytes,
        "status": status,
        "recorded_at": recorded_at,
    }


def get_recent_traffic(limit: int = 20, db_path: str = DB_PATH) -> list[dict]:
    init_traffic_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, interface, rx_kbps, tx_kbps, rx_bytes, tx_bytes, status, recorded_at
            FROM network_traffic
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
