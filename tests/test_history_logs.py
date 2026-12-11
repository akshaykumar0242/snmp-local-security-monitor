import os
import tempfile
import unittest

from us11_history_logs.history_service import ensure_history_tables, get_db_connection, query_history_and_incidents


class TestUS11(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        ensure_history_tables(self.db_path)
        with get_db_connection(self.db_path) as conn:
            conn.execute("INSERT INTO monitoring_history (timestamp, metric_type, value, unit, details) VALUES (?, ?, ?, ?, ?);", ("2026-12-11 10:00:00", "CPU", 50.0, "%", "ok"))
            conn.execute("INSERT INTO incident_logs (timestamp, incident_type, severity, message) VALUES (?, ?, ?, ?);", ("2026-12-11 10:15:00", "CPU_BREACH", "HIGH", "high cpu"))
            conn.commit()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_filters(self):
        r1 = query_history_and_incidents(db_path=self.db_path, start_time="2026-12-11 10:05:00")
        self.assertEqual(r1["total_count"], 1)
        r2 = query_history_and_incidents(db_path=self.db_path, category="history", log_type="CPU")
        self.assertEqual(r2["total_count"], 1)


if __name__ == "__main__":
    unittest.main()
