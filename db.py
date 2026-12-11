
import sqlite3
from pathlib import Path

# Project paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "monitor.db"


def get_connection():
    """Create a database connection."""
    DATA_DIR.mkdir(exist_ok=True)

    conn = sqlite3.connect(
        DB_PATH,
        timeout=10,
        check_same_thread=False
    )

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


def get_recent_metrics(limit=30):
    """Retrieve recent monitoring readings from SQLite."""

    limit = int(limit)

    if limit < 1:
        raise ValueError("Limit must be greater than zero.")

    conn = get_connection()

    try:
        rows = conn.execute("""
            SELECT
                id,
                timestamp,
                cpu_usage,
                ram_usage,
                network_in,
                network_out,
                gpu_utilization,
                gpu_memory_used,
                gpu_memory_total
            FROM metrics
            ORDER BY timestamp DESC, id DESC
            LIMIT ?
        """, (limit,)).fetchall()

        # Return readings in chronological order
        return [dict(row) for row in reversed(rows)]

    finally:
        conn.close()


def init_db():
    """Initialize database and create required tables."""

    with get_connection() as conn:

        # Enable Write-Ahead Logging
        conn.execute("PRAGMA journal_mode=WAL")

        # Metrics table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                cpu_usage REAL,
                ram_usage REAL,
                network_in REAL,
                network_out REAL,
                gpu_utilization REAL,
                gpu_memory_used REAL,
                gpu_memory_total REAL
            )
        """)

        # Add GPU columns to existing databases if missing
        existing_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(metrics)"
            ).fetchall()
        }

        gpu_columns = {
            "gpu_utilization": "REAL",
            "gpu_memory_used": "REAL",
            "gpu_memory_total": "REAL"
        }

        for column_name, column_type in gpu_columns.items():
            if column_name not in existing_columns:
                conn.execute(
                    f"ALTER TABLE metrics ADD COLUMN "
                    f"{column_name} {column_type}"
                )

        # Threshold settings table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS thresholds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_name TEXT UNIQUE NOT NULL,
                threshold_value REAL NOT NULL
            )
        """)

        # SNMP configuration table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS snmp_config (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                host TEXT,
                port INTEGER DEFAULT 161,
                community TEXT,
                enabled INTEGER DEFAULT 0
            )
        """)

        # System events table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS system_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL
            )
        """)

        # Incidents table (US09 and US10)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                incident_type TEXT NOT NULL,
                metric_name TEXT NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                actual_value REAL,
                threshold_value REAL,
                status TEXT NOT NULL DEFAULT 'OPEN'
            )
        """)

        # Index for faster incident history and cooldown checks
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_incidents_cooldown
            ON incidents (incident_type, metric_name, timestamp)
        """)

        # Default monitoring thresholds
        defaults = [
            ("cpu", 80),
            ("ram", 85),
            ("network_in", 5000),
            ("network_out", 5000)
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO thresholds
            (metric_name, threshold_value)
            VALUES (?, ?)
        """, defaults)

    print("Database initialized successfully!")


if __name__ == "__main__":
    init_db()
