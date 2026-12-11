
from flask import Flask, request, jsonify, render_template
import math

from db import get_connection, init_db
from controller import monitor_controller


# Initialize Flask application
app = Flask(__name__)

# Initialize database
init_db()


# Home route
@app.route("/")
def home():
    return jsonify({
        "message": "Local Monitoring System Backend",
        "status": "Running"
    })


# Get all monitoring thresholds
@app.route("/settings/thresholds", methods=["GET"])
def get_thresholds():

    with get_connection() as conn:
        thresholds = conn.execute(
            "SELECT metric_name, threshold_value FROM thresholds"
        ).fetchall()

    return jsonify([
        {
            "metric": row["metric_name"],
            "threshold": row["threshold_value"]
        }
        for row in thresholds
    ])


# Update monitoring thresholds
@app.route("/settings/thresholds", methods=["PUT"])
def update_thresholds():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON data"}), 400

    metric = data.get("metric")
    value = data.get("threshold")

    allowed_metrics = ["cpu", "ram", "network_in", "network_out"]

    if metric not in allowed_metrics:
        return jsonify({"error": "Invalid metric name"}), 400

    try:
        value = float(value)
    except (TypeError, ValueError):
        return jsonify({"error": "Threshold must be a number"}), 400

    if not math.isfinite(value):
        return jsonify({"error": "Threshold must be a finite number"}), 400

    if metric in ["cpu", "ram"] and not 1 <= value <= 100:
        return jsonify({
            "error": "CPU and RAM thresholds must be between 1 and 100"
        }), 400

    if metric in ["network_in", "network_out"] and not 1 <= value <= 1000000:
        return jsonify({
            "error": "Network thresholds must be between 1 and 1000000"
        }), 400

    with get_connection() as conn:
        cursor = conn.execute("""
            UPDATE thresholds
            SET threshold_value = ?
            WHERE metric_name = ?
        """, (value, metric))

        if cursor.rowcount == 0:
            return jsonify({"error": "Threshold not found"}), 404

    return jsonify({
        "message": "Threshold updated successfully",
        "metric": metric,
        "threshold": value
    })


# Threshold settings page
@app.route("/settings", methods=["GET", "POST"])
def settings():

    limits = {
        "cpu": (1, 100),
        "ram": (1, 100),
        "network_in": (1, 1000000),
        "network_out": (1, 1000000)
    }

    errors = []
    success = None

    # Retrieve current thresholds
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT metric_name, threshold_value FROM thresholds"
        ).fetchall()

    current_values = {
        row["metric_name"]: row["threshold_value"]
        for row in rows
    }

    form_values = current_values.copy()

    if request.method == "POST":

        validated_values = {}

        for metric, (minimum, maximum) in limits.items():

            raw_value = request.form.get(metric, "").strip()
            form_values[metric] = raw_value

            if not raw_value:
                errors.append(f"{metric}: Value cannot be empty.")
                continue

            try:
                value = float(raw_value)
            except ValueError:
                errors.append(f"{metric}: Enter a valid number.")
                continue

            if not math.isfinite(value):
                errors.append(f"{metric}: Enter a finite number.")
                continue

            if not minimum <= value <= maximum:
                errors.append(
                    f"{metric}: Value must be between "
                    f"{minimum} and {maximum}."
                )
                continue

            validated_values[metric] = value

        if not errors:

            with get_connection() as conn:

                for metric, value in validated_values.items():
                    conn.execute("""
                        UPDATE thresholds
                        SET threshold_value = ?
                        WHERE metric_name = ?
                    """, (value, metric))

            success = "All monitoring thresholds updated successfully!"
            form_values = validated_values

    # Retrieve active incidents for the alert banner
    with get_connection() as conn:
        active_incidents = conn.execute("""
            SELECT *
            FROM incidents
            WHERE status = 'OPEN'
            ORDER BY timestamp DESC
            LIMIT 5
        """).fetchall()

    return render_template(
        "settings.html",
        form_values=form_values,
        errors=errors,
        success=success,
        active_incidents=[dict(row) for row in active_incidents]
    ), (400 if errors else 200)


# Start monitoring
@app.route("/monitor/start", methods=["POST"])
def start_monitoring():

    started = monitor_controller.start()

    if started:
        return jsonify({
            "message": "Monitoring started",
            "status": "running"
        }), 200

    return jsonify({
        "message": "Monitoring is already running",
        "status": "running"
    }), 200


# Stop monitoring
@app.route("/monitor/stop", methods=["POST"])
def stop_monitoring():

    stopped = monitor_controller.stop()

    if stopped:
        return jsonify({
            "message": "Monitoring stopped",
            "status": "stopped"
        }), 200

    if monitor_controller.is_running():
        return jsonify({
            "message": "Monitoring is still shutting down",
            "status": "stopping"
        }), 503

    return jsonify({
        "message": "Monitoring is already stopped",
        "status": "stopped"
    }), 200


# Check monitoring status
@app.route("/monitor/status", methods=["GET"])
def monitoring_status():

    running = monitor_controller.is_running()

    return jsonify({
        "status": "running" if running else "stopped",
        "running": running
    })


# Display recent incidents
@app.route("/alerts", methods=["GET"])
def alerts():

    with get_connection() as conn:
        incidents = conn.execute("""
            SELECT *
            FROM incidents
            ORDER BY timestamp DESC
            LIMIT 10
        """).fetchall()

    return render_template(
        "alerts.html",
        incidents=[dict(row) for row in incidents]
    )


# Start Flask development server
if __name__ == "__main__":
    app.run(debug=True)
