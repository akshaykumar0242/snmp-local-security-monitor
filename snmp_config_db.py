"""SQLite helper for the snmp_config table (US08)."""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitor.db")

DEFAULTS = {
    "host": "127.0.0.1",
    "port": 161,
    "community": "public",
    "interval": 5,
    "oids": "1.3.6.1.2.1.1.1.0,1.3.6.1.2.1.1.3.0",  # sysDescr, sysUpTime
}


def init_snmp_config():
    """Create the table and the single default row. Safe to call many times."""
    with sqlite3.connect(DB_PATH) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS snmp_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            host TEXT NOT NULL,
            port INTEGER NOT NULL,
            community TEXT NOT NULL,
            interval INTEGER NOT NULL,
            oids TEXT NOT NULL)""")
        c.execute("""INSERT OR IGNORE INTO snmp_config
            (id, host, port, community, interval, oids)
            VALUES (1, :host, :port, :community, :interval, :oids)""", DEFAULTS)


def get_snmp_config():
    """Return the saved config as a dict (defaults if anything is wrong)."""
    try:
        with sqlite3.connect(DB_PATH) as c:
            c.row_factory = sqlite3.Row
            row = c.execute("SELECT * FROM snmp_config WHERE id = 1").fetchone()
            return dict(row) if row else dict(DEFAULTS)
    except sqlite3.Error:
        return dict(DEFAULTS)


def save_snmp_config(host, port, community, interval, oids):
    with sqlite3.connect(DB_PATH) as c:
        c.execute("""UPDATE snmp_config SET host=?, port=?, community=?,
                     interval=?, oids=? WHERE id=1""",
                  (host, int(port), community, int(interval), oids))
