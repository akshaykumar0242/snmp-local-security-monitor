from flask import Blueprint, redirect, render_template, request, url_for

from alerts_db import acknowledge_alert, list_alerts

alerts_bp = Blueprint(
    "us13_alerts",
    __name__,
    template_folder="templates",
    url_prefix="/alerts",
)


@alerts_bp.get("/")
def alerts_index() -> str:
    incidents = list_alerts(limit=100)
    unacked_count = sum(1 for item in incidents if item["ack_status"] != "ACKNOWLEDGED")
    return render_template(
        "alerts.html",
        incidents=incidents,
        unacked_count=unacked_count,
    )


@alerts_bp.post("/<int:alert_id>/acknowledge")
def acknowledge_incident(alert_id: int):
    acknowledge_alert(alert_id)
    next_url = request.form.get("next")
    if next_url and next_url.startswith("/"):
        return redirect(next_url)
    return redirect(url_for("us13_alerts.alerts_index"))
