from __future__ import annotations

import os
from flask import Blueprint, Flask, current_app, jsonify, render_template, request

from .history_service import DEFAULT_DB_PATH, query_history_and_incidents, seed_sample_history

history_bp = Blueprint("history_bp", __name__, template_folder="templates")


def _resolve_db_path() -> str:
    return current_app.config.get("DATABASE_PATH", DEFAULT_DB_PATH)


@history_bp.route("/history", methods=["GET"])
def view_history():
    start_time = request.args.get("start", "").strip()
    end_time = request.args.get("end", "").strip()
    category = request.args.get("category", "all").strip()
    log_type = request.args.get("log_type", "all").strip()

    result = query_history_and_incidents(
        db_path=_resolve_db_path(),
        start_time=start_time or None,
        end_time=end_time or None,
        category=category or "all",
        log_type=log_type or "all",
    )
    return render_template(
        "history.html",
        records=result["records"],
        total_count=result["total_count"],
        history_count=result["history_count"],
        incident_count=result["incident_count"],
        available_types=result["available_types"],
        filters={"start": start_time, "end": end_time, "category": category or "all", "log_type": log_type or "all"},
    )


@history_bp.route("/api/history", methods=["GET"])
def api_history():
    result = query_history_and_incidents(
        db_path=_resolve_db_path(),
        start_time=request.args.get("start", "").strip() or None,
        end_time=request.args.get("end", "").strip() or None,
        category=request.args.get("category", "all").strip() or "all",
        log_type=request.args.get("log_type", "all").strip() or "all",
    )
    return jsonify(result)


def create_standalone_app(db_path: str = DEFAULT_DB_PATH, seed_demo: bool = True) -> Flask:
    app = Flask(__name__, template_folder="templates")
    app.config["DATABASE_PATH"] = db_path
    if seed_demo:
        seed_sample_history(db_path)
    app.register_blueprint(history_bp)
    return app


if __name__ == "__main__":
    app = create_standalone_app(db_path=os.environ.get("MONITORING_DB_PATH", "monitoring.db"), seed_demo=True)
    app.run(host="127.0.0.1", port=5051, debug=True)
