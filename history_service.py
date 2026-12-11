from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_DB_PATH = os.environ.get("MONITORING_DB_PATH", "monitoring.db")


def get_db_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def ensure_history_tables(db_path: str = DEFAULT_DB_PATH) -> None:
    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS monitoring_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                metric_type TEXT NOT NULL,
                value REAL,
                unit TEXT DEFAULT '',
                source TEXT DEFAULT 'local',
                details TEXT DEFAULT ''
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS incident_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                incident_type TEXT NOT NULL,
                severity TEXT DEFAULT 'MEDIUM',
                metric_value REAL,
                threshold_value REAL,
                message TEXT NOT NULL,
                acknowledged INTEGER DEFAULT 0
            );
            """
        )
        conn.commit()


def normalize_timestamp(ts_value: Optional[str]) -> Optional[str]:
    if not ts_value:
        return None
    cleaned = ts_value.strip()
    if not cleaned:
        return None
    if "T" in cleaned and len(cleaned) == 16:
        cleaned = cleaned.replace("T", " ") + ":00"
    elif "T" in cleaned:
        cleaned = cleaned.replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m-%d 00:00:00") if fmt == "%Y-%m-%d" else dt.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return None


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    cur = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?;", (table_name,))
    return cur.fetchone() is not None


def _table_columns(conn: sqlite3.Connection, table_name: str) -> List[str]:
    cur = conn.execute(f"PRAGMA table_info({table_name});")
    return [row["name"] for row in cur.fetchall()]


def _build_time_clause(ts_col: str, start_ts: Optional[str], end_ts: Optional[str]) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if start_ts:
        clauses.append(f"replace({ts_col}, 'T', ' ') >= ?")
        params.append(start_ts)
    if end_ts:
        clauses.append(f"replace({ts_col}, 'T', ' ') <= ?")
        params.append(end_ts)
    return ("WHERE " + " AND ".join(clauses), params) if clauses else ("", params)


def query_history_and_incidents(
    db_path: str = DEFAULT_DB_PATH,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    category: str = "all",
    log_type: str = "all",
    limit: int = 250,
) -> Dict[str, Any]:
    ensure_history_tables(db_path)

    norm_start = normalize_timestamp(start_time)
    norm_end = normalize_timestamp(end_time)
    if end_time and len(end_time.strip()) == 10 and norm_end:
        norm_end = norm_end.replace("00:00:00", "23:59:59")

    cat_clean = (category or "all").strip().lower()
    type_clean = (log_type or "all").strip().lower()
    records: List[Dict[str, Any]] = []
    available_types = set()

    with get_db_connection(db_path) as conn:
        if cat_clean in ("all", "history", "monitoring"):
            where_sql, params = _build_time_clause("timestamp", norm_start, norm_end)
            rows = conn.execute(
                f"SELECT id, timestamp, metric_type, value, unit, source, details FROM monitoring_history {where_sql} ORDER BY timestamp DESC LIMIT ?;",
                params + [limit],
            ).fetchall()
            for r in rows:
                val_str = f"{r['value']} {r['unit']}".strip() if r["value"] is not None else "-"
                records.append({
                    "id": f"HIST-{r['id']}",
                    "timestamp": str(r["timestamp"]).replace("T", " "),
                    "category": "Monitoring History",
                    "log_type": str(r["metric_type"]).upper(),
                    "severity": "INFO",
                    "summary": f"Reading: {val_str}" + (f" ({r['details']})" if r["details"] else ""),
                    "source": r["source"] or "local",
                })
            if _table_exists(conn, "metrics") and "timestamp" in _table_columns(conn, "metrics"):
                m_where, m_params = _build_time_clause("timestamp", norm_start, norm_end)
                m_rows = conn.execute(f"SELECT * FROM metrics {m_where} ORDER BY timestamp DESC LIMIT ?;", m_params + [limit]).fetchall()
                for idx, r in enumerate(m_rows, start=1):
                    d = dict(r)
                    parts = [f"{k}={d[k]}" for k in ("cpu", "cpu_percent", "ram", "ram_percent", "rx_kbps", "tx_kbps") if k in d and d[k] is not None]
                    records.append({
                        "id": f"MET-{d.get('id', idx)}",
                        "timestamp": str(d["timestamp"]).replace("T", " "),
                        "category": "Monitoring History",
                        "log_type": str(d.get("metric_type", "SYSTEM")).upper(),
                        "severity": "INFO",
                        "summary": ", ".join(parts) if parts else "System metric snapshot",
                        "source": "metrics-table",
                    })

        if cat_clean in ("all", "incident", "incidents"):
            where_sql, params = _build_time_clause("timestamp", norm_start, norm_end)
            rows = conn.execute(
                f"SELECT id, timestamp, incident_type, severity, metric_value, threshold_value, message FROM incident_logs {where_sql} ORDER BY timestamp DESC LIMIT ?;",
                params + [limit],
            ).fetchall()
            for r in rows:
                extra = f" [Value: {r['metric_value']} vs Limit: {r['threshold_value']}]" if r["metric_value"] is not None and r["threshold_value"] is not None else ""
                records.append({
                    "id": f"INC-{r['id']}",
                    "timestamp": str(r["timestamp"]).replace("T", " "),
                    "category": "Incident Log",
                    "log_type": str(r["incident_type"]).upper(),
                    "severity": str(r["severity"] or "MEDIUM").upper(),
                    "summary": f"{r['message']}{extra}",
                    "source": "alert-engine",
                })
            if _table_exists(conn, "incidents") and "timestamp" in _table_columns(conn, "incidents"):
                i_where, i_params = _build_time_clause("timestamp", norm_start, norm_end)
                i_rows = conn.execute(f"SELECT * FROM incidents {i_where} ORDER BY timestamp DESC LIMIT ?;", i_params + [limit]).fetchall()
                for idx, r in enumerate(i_rows, start=1):
                    d = dict(r)
                    records.append({
                        "id": f"ALT-{d.get('id', idx)}",
                        "timestamp": str(d["timestamp"]).replace("T", " "),
                        "category": "Incident Log",
                        "log_type": str(d.get("incident_type") or d.get("type") or "THRESHOLD_BREACH").upper(),
                        "severity": str(d.get("severity", "HIGH")).upper(),
                        "summary": str(d.get("message") or d.get("description") or "Recorded incident"),
                        "source": "incidents-table",
                    })

    for item in records:
        if item.get("log_type"):
            available_types.add(str(item["log_type"]))

    if type_clean not in ("", "all"):
        records = [r for r in records if str(r.get("log_type", "")).lower() == type_clean]

    records.sort(key=lambda r: str(r.get("timestamp", "")), reverse=True)
    records = records[: max(1, int(limit))]

    return {
        "records": records,
        "total_count": len(records),
        "history_count": sum(1 for r in records if r["category"] == "Monitoring History"),
        "incident_count": sum(1 for r in records if r["category"] == "Incident Log"),
        "available_types": sorted(available_types),
        "applied_filters": {
            "start_time": norm_start or "",
            "end_time": norm_end or "",
            "category": cat_clean,
            "log_type": type_clean,
        },
    }


def seed_sample_history(db_path: str = DEFAULT_DB_PATH) -> None:
    ensure_history_tables(db_path)
    with get_db_connection(db_path) as conn:
        if conn.execute("SELECT COUNT(*) AS c FROM monitoring_history;").fetchone()["c"] == 0:
            conn.executemany(
                "INSERT INTO monitoring_history (timestamp, metric_type, value, unit, source, details) VALUES (?, ?, ?, ?, ?, ?);",
                [
                    ("2026-12-11 10:30:00", "CPU", 42.5, "%", "psutil", "Normal load"),
                    ("2026-12-11 10:45:00", "RAM", 68.2, "%", "psutil", "10.9 GB / 16 GB used"),
                    ("2026-12-11 11:00:00", "NETWORK", 315.4, "KB/s", "net_io", "en0 active traffic"),
                ],
            )
        if conn.execute("SELECT COUNT(*) AS c FROM incident_logs;").fetchone()["c"] == 0:
            conn.executemany(
                "INSERT INTO incident_logs (timestamp, incident_type, severity, metric_value, threshold_value, message) VALUES (?, ?, ?, ?, ?, ?);",
                [
                    ("2026-12-11 10:50:00", "CPU_BREACH", "HIGH", 91.4, 85.0, "CPU usage exceeded configured threshold"),
                    ("2026-12-11 11:08:00", "PORT_ANOMALY", "MEDIUM", None, None, "Unexpected open local port detected"),
                ],
            )
        conn.commit()
