import csv
import io
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_DB_PATH = os.environ.get("MONITOR_DB_PATH", "monitoring.db")


def get_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?;",
        (table_name,),
    ).fetchone()
    return row is not None


def _get_columns(conn: sqlite3.Connection, table_name: str) -> List[str]:
    if not _table_exists(conn, table_name):
        return []
    rows = conn.execute(f"PRAGMA table_info({table_name});").fetchall()
    return [r["name"] for r in rows]


def _pick_column(columns: List[str], candidates: List[str]) -> Optional[str]:
    lower_map = {c.lower(): c for c in columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def generate_system_report(
    db_path: str = DEFAULT_DB_PATH,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
) -> Dict[str, Any]:
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    report: Dict[str, Any] = {
        "generated_at": generated_at,
        "filters": {
            "start_time": start_time or "",
            "end_time": end_time or "",
        },
        "device_summary": {
            "sample_count": 0,
            "avg_cpu_percent": 0.0,
            "peak_cpu_percent": 0.0,
            "avg_ram_percent": 0.0,
            "peak_ram_percent": 0.0,
            "avg_net_in_kbps": 0.0,
            "peak_net_in_kbps": 0.0,
            "avg_net_out_kbps": 0.0,
            "peak_net_out_kbps": 0.0,
            "first_timestamp": None,
            "last_timestamp": None,
        },
        "incident_summary": {
            "total_alerts": 0,
            "by_metric": {},
            "by_severity": {},
            "recent_incidents": [],
        },
    }

    if not os.path.exists(db_path):
        return report

    conn = get_connection(db_path)
    try:
        if _table_exists(conn, "metrics"):
            cols = _get_columns(conn, "metrics")
            ts_col = _pick_column(cols, ["timestamp", "created_at", "recorded_at", "time"])
            cpu_col = _pick_column(cols, ["cpu_percent", "cpu_usage", "cpu"])
            ram_col = _pick_column(cols, ["ram_percent", "memory_percent", "ram_usage", "ram"])
            in_col = _pick_column(cols, ["net_in_kbps", "bytes_recv_kbps", "rx_kbps", "incoming_kbps"])
            out_col = _pick_column(cols, ["net_out_kbps", "bytes_sent_kbps", "tx_kbps", "outgoing_kbps"])

            where_clauses: List[str] = []
            params: List[Any] = []
            if ts_col and start_time:
                where_clauses.append(f"{ts_col} >= ?")
                params.append(start_time)
            if ts_col and end_time:
                where_clauses.append(f"{ts_col} <= ?")
                params.append(end_time)

            where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

            def agg_expr(col: Optional[str], fn: str) -> str:
                return f"COALESCE({fn}({col}), 0.0)" if col else "0.0"

            ts_min = f"MIN({ts_col})" if ts_col else "NULL"
            ts_max = f"MAX({ts_col})" if ts_col else "NULL"

            query = f"""
                SELECT
                    COUNT(*) AS sample_count,
                    {agg_expr(cpu_col, 'AVG')} AS avg_cpu,
                    {agg_expr(cpu_col, 'MAX')} AS peak_cpu,
                    {agg_expr(ram_col, 'AVG')} AS avg_ram,
                    {agg_expr(ram_col, 'MAX')} AS peak_ram,
                    {agg_expr(in_col, 'AVG')} AS avg_in,
                    {agg_expr(in_col, 'MAX')} AS peak_in,
                    {agg_expr(out_col, 'AVG')} AS avg_out,
                    {agg_expr(out_col, 'MAX')} AS peak_out,
                    {ts_min} AS first_ts,
                    {ts_max} AS last_ts
                FROM metrics
                {where_sql};
            """
            row = conn.execute(query, params).fetchone()
            if row:
                report["device_summary"] = {
                    "sample_count": int(row["sample_count"] or 0),
                    "avg_cpu_percent": round(float(row["avg_cpu"] or 0.0), 2),
                    "peak_cpu_percent": round(float(row["peak_cpu"] or 0.0), 2),
                    "avg_ram_percent": round(float(row["avg_ram"] or 0.0), 2),
                    "peak_ram_percent": round(float(row["peak_ram"] or 0.0), 2),
                    "avg_net_in_kbps": round(float(row["avg_in"] or 0.0), 2),
                    "peak_net_in_kbps": round(float(row["peak_in"] or 0.0), 2),
                    "avg_net_out_kbps": round(float(row["avg_out"] or 0.0), 2),
                    "peak_net_out_kbps": round(float(row["peak_out"] or 0.0), 2),
                    "first_timestamp": row["first_ts"],
                    "last_timestamp": row["last_ts"],
                }

        incident_table = None
        for candidate in ("incidents", "alerts"):
            if _table_exists(conn, candidate):
                incident_table = candidate
                break

        if incident_table:
            cols = _get_columns(conn, incident_table)
            ts_col = _pick_column(cols, ["timestamp", "created_at", "triggered_at", "time"])
            metric_col = _pick_column(cols, ["metric_type", "metric", "category", "type"])
            severity_col = _pick_column(cols, ["severity", "level", "status"])
            value_col = _pick_column(cols, ["actual_value", "value", "reading"])
            threshold_col = _pick_column(cols, ["threshold_value", "threshold", "limit_value"])
            msg_col = _pick_column(cols, ["message", "description", "details"])

            where_clauses = []
            params = []
            if ts_col and start_time:
                where_clauses.append(f"{ts_col} >= ?")
                params.append(start_time)
            if ts_col and end_time:
                where_clauses.append(f"{ts_col} <= ?")
                params.append(end_time)

            where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
            order_sql = f"ORDER BY {ts_col} DESC" if ts_col else "ORDER BY rowid DESC"

            rows = conn.execute(
                f"SELECT * FROM {incident_table} {where_sql} {order_sql};",
                params,
            ).fetchall()

            by_metric: Dict[str, int] = {}
            by_severity: Dict[str, int] = {}
            recent_incidents: List[Dict[str, Any]] = []

            for r in rows:
                r_dict = dict(r)
                m_val = str(r_dict.get(metric_col) or "General") if metric_col else "General"
                s_val = str(r_dict.get(severity_col) or "Alert") if severity_col else "Alert"

                by_metric[m_val] = by_metric.get(m_val, 0) + 1
                by_severity[s_val] = by_severity.get(s_val, 0) + 1

                recent_incidents.append(
                    {
                        "timestamp": r_dict.get(ts_col, "N/A") if ts_col else "N/A",
                        "metric": m_val,
                        "severity": s_val,
                        "value": r_dict.get(value_col, "") if value_col else "",
                        "threshold": r_dict.get(threshold_col, "") if threshold_col else "",
                        "message": r_dict.get(msg_col, "") if msg_col else "",
                    }
                )

            report["incident_summary"] = {
                "total_alerts": len(rows),
                "by_metric": by_metric,
                "by_severity": by_severity,
                "recent_incidents": recent_incidents[:50],
            }
    finally:
        conn.close()

    return report


def render_report_csv(report: Dict[str, Any]) -> Tuple[str, str]:
    output = io.StringIO()
    writer = csv.writer(output)

    dev = report["device_summary"]
    inc = report["incident_summary"]

    writer.writerow(["SNMP Security Monitoring System - Health & Incident Report"])
    writer.writerow(["Generated At", report["generated_at"]])
    writer.writerow(["Filter Start", report["filters"]["start_time"] or "All"])
    writer.writerow(["Filter End", report["filters"]["end_time"] or "All"])
    writer.writerow([])

    writer.writerow(["DEVICE STATUS SUMMARY"])
    writer.writerow(["Metric", "Average", "Peak", "Unit"])
    writer.writerow(["CPU Usage", dev["avg_cpu_percent"], dev["peak_cpu_percent"], "%"])
    writer.writerow(["RAM Usage", dev["avg_ram_percent"], dev["peak_ram_percent"], "%"])
    writer.writerow(["Network Incoming", dev["avg_net_in_kbps"], dev["peak_net_in_kbps"], "KB/s"])
    writer.writerow(["Network Outgoing", dev["avg_net_out_kbps"], dev["peak_net_out_kbps"], "KB/s"])
    writer.writerow(["Total Metric Samples", dev["sample_count"], "", "rows"])
    writer.writerow([])

    writer.writerow(["INCIDENT & ALERT SUMMARY"])
    writer.writerow(["Total Logged Alerts", inc["total_alerts"]])
    writer.writerow(["Category / Metric", "Alert Count"])
    for k, v in inc["by_metric"].items():
        writer.writerow([k, v])
    writer.writerow([])

    writer.writerow(["INCIDENT RECORDS"])
    writer.writerow(["Timestamp", "Metric", "Severity", "Observed Value", "Threshold", "Details"])
    for item in inc["recent_incidents"]:
        writer.writerow(
            [
                item["timestamp"],
                item["metric"],
                item["severity"],
                item["value"],
                item["threshold"],
                item["message"],
            ]
        )

    filename = f"system_health_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return output.getvalue(), filename
