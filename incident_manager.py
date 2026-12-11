
from db import get_connection


# Cooldown duration in seconds
COOLDOWN_SECONDS = 60


def is_in_cooldown(incident_type, metric_name):
    """
    Check whether the same incident was recorded
    within the cooldown period.
    """

    with get_connection() as conn:

        incident = conn.execute("""
            SELECT id
            FROM incidents
            WHERE incident_type = ?
              AND metric_name = ?
              AND timestamp >= datetime('now', ?)
            ORDER BY timestamp DESC
            LIMIT 1
        """, (
            incident_type,
            metric_name,
            f"-{COOLDOWN_SECONDS} seconds"
        )).fetchone()

    return incident is not None


def record_incident(
    incident_type,
    metric_name,
    severity,
    message,
    actual_value=None,
    threshold_value=None
):
    """
    Record an incident if it is not in cooldown.
    """

    # Prevent repeated incidents
    if is_in_cooldown(incident_type, metric_name):
        return False

    with get_connection() as conn:

        conn.execute("""
            INSERT INTO incidents (
                incident_type,
                metric_name,
                severity,
                message,
                actual_value,
                threshold_value
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            incident_type,
            metric_name,
            severity,
            message,
            actual_value,
            threshold_value
        ))

    print(f"[{severity}] {message}")

    return True


def get_recent_incidents(limit=10):
    """
    Retrieve the latest incidents from SQLite.
    """

    with get_connection() as conn:

        incidents = conn.execute("""
            SELECT *
            FROM incidents
            ORDER BY timestamp DESC
            LIMIT ?
        """, (limit,)).fetchall()

    return [dict(row) for row in incidents]
