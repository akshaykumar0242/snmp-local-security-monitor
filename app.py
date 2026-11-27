"""Standalone test app for US08. When merging with BP's app.py, copy only the
snmp_settings() route + the 3 lines marked MERGE."""
from flask import Flask, render_template, request, flash, redirect, url_for
from snmp_config_db import init_snmp_config, get_snmp_config, save_snmp_config  # MERGE
from collectors.snmp_client import test_connection                              # MERGE

app = Flask(__name__)
app.secret_key = "change-me"   # needed for flash()
init_snmp_config()             # MERGE: call once at startup


@app.route("/")
def home():
    return redirect(url_for("snmp_settings"))


@app.route("/settings/snmp", methods=["GET", "POST"])
def snmp_settings():
    results = None
    form = None
    if request.method == "POST":
        action = request.form.get("action")
        try:
            host = request.form["host"].strip()
            community = request.form["community"].strip()
            oids = request.form["oids"].strip()
            port = int(request.form["port"])
            interval = int(request.form["interval"])
            if not (1 <= port <= 65535) or interval < 1 or not host or not community:
                raise ValueError
        except (ValueError, KeyError):
            flash("Invalid input: check host, port (1-65535), polling interval (>=1) and community.", "error")
            return redirect(url_for("snmp_settings"))

        if action == "save":
            save_snmp_config(host, port, community, interval, oids)
            flash("SNMP settings saved.", "success")
            return redirect(url_for("snmp_settings"))
        if action == "test":
            form = dict(host=host, port=port, community=community, interval=interval, oids=oids)
            results = test_connection(form)  # tests what is in the form, even if unsaved

    return render_template("settings.html", cfg=form or get_snmp_config(), results=results)


if __name__ == "__main__":
    app.run(debug=True)
