import os
import sqlite3
import tempfile
import unittest
from us14_reports.report_service import generate_system_report, render_report_csv


class TestUS14Reports(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "CREATE TABLE metrics (id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT, cpu_percent REAL, ram_percent REAL, net_in_kbps REAL, net_out_kbps REAL);"
        )
        conn.execute(
            "CREATE TABLE incidents (id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT, metric_type TEXT, severity TEXT, actual_value REAL, threshold_value REAL, message TEXT);"
        )
        conn.executemany(
            "INSERT INTO metrics (timestamp, cpu_percent, ram_percent, net_in_kbps, net_out_kbps) VALUES (?, ?, ?, ?, ?);",
            [
                ("2026-12-11 10:00:00", 20.0, 40.0, 100.0, 50.0),
                ("2026-12-11 10:05:00", 60.0, 80.0, 300.0, 150.0),
            ],
        )
        conn.executemany(
            "INSERT INTO incidents (timestamp, metric_type, severity, actual_value, threshold_value, message) VALUES (?, ?, ?, ?, ?, ?);",
            [
                ("2026-12-11 10:05:00", "CPU", "High", 60.0, 50.0, "CPU exceeded 50%"),
                ("2026-12-11 10:05:00", "RAM", "Critical", 80.0, 75.0, "RAM exceeded 75%"),
            ],
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        os.close(self.db_fd)
        os.unlink(self.db_path)

    def test_summary_averages_peaks_and_alerts(self):
        report = generate_system_report(db_path=self.db_path)
        dev = report["device_summary"]
        inc = report["incident_summary"]

        self.assertEqual(dev["sample_count"], 2)
        self.assertEqual(dev["avg_cpu_percent"], 40.0)
        self.assertEqual(dev["peak_cpu_percent"], 60.0)
        self.assertEqual(dev["avg_ram_percent"], 60.0)
        self.assertEqual(dev["peak_ram_percent"], 80.0)
        self.assertEqual(dev["avg_net_in_kbps"], 200.0)
        self.assertEqual(dev["peak_net_in_kbps"], 300.0)
        self.assertEqual(inc["total_alerts"], 2)
        self.assertEqual(inc["by_metric"]["CPU"], 1)
        self.assertEqual(inc["by_metric"]["RAM"], 1)

    def test_csv_export_output(self):
        report = generate_system_report(db_path=self.db_path)
        csv_text, filename = render_report_csv(report)

        self.assertTrue(filename.endswith(".csv"))
        self.assertIn("CPU Usage,40.0,60.0,%", csv_text)
        self.assertIn("RAM Usage,60.0,80.0,%", csv_text)
        self.assertIn("Total Logged Alerts,2", csv_text)


if __name__ == "__main__":
    unittest.main()
