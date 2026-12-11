import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "monitor.db"


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_port_checks_table(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS port_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                checked_at TEXT NOT NULL DEFAULT (datetime('now')),
                host TEXT NOT NULL,
                port INTEGER,
                raw_port TEXT NOT NULL,
                status TEXT NOT NULL,
                detail TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_port_results(
    results: list[dict[str, Any]],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> int:
    init_port_checks_table(db_path)
    rows = [
        (
            item["host"],
            item["port"],
            str(item["raw_port"]),
            item["status"],
            item["detail"],
        )
        for item in results
    ]
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO port_checks (host, port, raw_port, status, detail)
            VALUES (?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    return len(rows)


def fetch_recent_port_checks(
    limit: int = 20,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    init_port_checks_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            SELECT id, checked_at, host, port, raw_port, status, detail
            FROM port_checks
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        )
        return [dict(row) for row in cur.fetchall()]
