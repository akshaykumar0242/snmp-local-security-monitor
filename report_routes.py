from flask import Blueprint, Response, current_app, jsonify, render_template, request
from us14_reports.report_service import (
    DEFAULT_DB_PATH,
    generate_system_report,
    render_report_csv,
)

reports_bp = Blueprint(
    "reports_bp",
    __name__,
    template_folder="templates",
)


def _resolve_db_path() -> str:
    return current_app.config.get("DATABASE_PATH", DEFAULT_DB_PATH)


@reports_bp.route("/reports", methods=["GET"])
def view_reports():
    start_time = request.args.get("start_time", "").strip() or None
    end_time = request.args.get("end_time", "").strip() or None
    report = generate_system_report(
        db_path=_resolve_db_path(),
        start_time=start_time,
        end_time=end_time,
    )
    return render_template("reports.html", report=report)


@reports_bp.route("/api/reports", methods=["GET"])
def api_reports():
    start_time = request.args.get("start_time", "").strip() or None
    end_time = request.args.get("end_time", "").strip() or None
    report = generate_system_report(
        db_path=_resolve_db_path(),
        start_time=start_time,
        end_time=end_time,
    )
    return jsonify(report)


@reports_bp.route("/reports/export.csv", methods=["GET"])
def export_reports_csv():
    start_time = request.args.get("start_time", "").strip() or None
    end_time = request.args.get("end_time", "").strip() or None
    report = generate_system_report(
        db_path=_resolve_db_path(),
        start_time=start_time,
        end_time=end_time,
    )
    csv_content, filename = render_report_csv(report)
    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
