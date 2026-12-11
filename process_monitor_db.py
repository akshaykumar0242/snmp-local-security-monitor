import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "monitor.db"


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_process_snapshots_table(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS process_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                captured_at TEXT NOT NULL DEFAULT (datetime('now')),
                pid INTEGER NOT NULL,
                name TEXT NOT NULL,
                cpu_percent REAL NOT NULL,
                mem_percent REAL NOT NULL,
                rss_kb INTEGER NOT NULL,
                is_abnormal INTEGER NOT NULL,
                flag_reason TEXT NOT NULL,
                cmdline TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_process_snapshots(
    processes: list[dict[str, Any]],
    top_n: int = 10,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> int:
    init_process_snapshots_table(db_path)
    ranked = sorted(
        processes,
        key=lambda p: (p["cpu_percent"] + p["mem_percent"], p["cpu_percent"], p["mem_percent"]),
        reverse=True,
    )[:top_n]

    rows = [
        (
            int(item["pid"]),
            str(item["name"]),
            round(float(item["cpu_percent"]), 2),
            round(float(item["mem_percent"]), 2),
            int(item["rss_kb"]),
            1 if item["is_abnormal"] else 0,
            str(item["flag_reason"]),
            str(item["cmdline"]),
        )
        for item in ranked
    ]

    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO process_snapshots (
                pid, name, cpu_percent, mem_percent, rss_kb, is_abnormal, flag_reason, cmdline
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    return len(rows)


def fetch_recent_process_snapshots(
    limit: int = 10,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    init_process_snapshots_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            SELECT id, captured_at, pid, name, cpu_percent, mem_percent, rss_kb, is_abnormal, flag_reason, cmdline
            FROM process_snapshots
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        )
        return [dict(row) for row in cur.fetchall()]
