
import threading
import time

import psutil

from db import get_connection
from gpu_monitor import get_gpu_metrics
from incident_manager import record_incident
from anomaly_detector import (
    detect_network_spike,
    detect_unexpected_ports,
    detect_unusual_processes
)


class MonitorController:

    def __init__(self):
        self.stop_event = threading.Event()
        self.thread = None
        self.lock = threading.Lock()

    def is_running(self):
        return self.thread is not None and self.thread.is_alive()

    def _log_event(self, event_type, message):

        with get_connection() as conn:
            conn.execute("""
                INSERT INTO system_events (event_type, severity, message)
                VALUES (?, ?, ?)
            """, (event_type, "INFO", message))

    def _collect_metrics(self, previous_net, elapsed):

        # Collect CPU and RAM usage
        cpu_usage = psutil.cpu_percent(interval=None)
        ram_usage = psutil.virtual_memory().percent

        # Calculate network usage in KB/s
        current_net = psutil.net_io_counters()

        network_in = max(
            0, (current_net.bytes_recv - previous_net.bytes_recv)
        ) / 1024 / elapsed

        network_out = max(
            0, (current_net.bytes_sent - previous_net.bytes_sent)
        ) / 1024 / elapsed

        # Collect GPU readings
        try:
            gpu_data = get_gpu_metrics()
        except Exception as error:
            print(f"GPU monitoring error: {error}")
            gpu_data = {
                "gpu_utilization": None,
                "gpu_memory_used": None,
                "gpu_memory_total": None
            }

        # Store all metrics in one database row
        with get_connection() as conn:
            conn.execute("""
                INSERT INTO metrics (
                    cpu_usage,
                    ram_usage,
                    network_in,
                    network_out,
                    gpu_utilization,
                    gpu_memory_used,
                    gpu_memory_total
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                cpu_usage,
                ram_usage,
                network_in,
                network_out,
                gpu_data["gpu_utilization"],
                gpu_data["gpu_memory_used"],
                gpu_data["gpu_memory_total"]
            ))

            # Load configured thresholds
            rows = conn.execute("""
                SELECT metric_name, threshold_value
                FROM thresholds
            """).fetchall()

        thresholds = {
            row["metric_name"]: row["threshold_value"]
            for row in rows
        }

        # Compare readings against configured thresholds
        readings = {
            "cpu": cpu_usage,
            "ram": ram_usage,
            "network_in": network_in,
            "network_out": network_out
        }

        for metric_name, actual_value in readings.items():

            threshold = thresholds.get(metric_name)

            if threshold is not None and actual_value > threshold:

                message = (
                    f"{metric_name} usage exceeded its limit: "
                    f"{actual_value:.2f} > {threshold:.2f}"
                )

                record_incident(
                    incident_type="THRESHOLD_EXCEEDED",
                    metric_name=metric_name,
                    severity="WARNING",
                    message=message,
                    actual_value=actual_value,
                    threshold_value=threshold
                )

        # Detect unusual incoming and outgoing network spikes
        network_anomalies = detect_network_spike(
            network_in,
            network_out
        )

        for anomaly in network_anomalies:
            record_incident(
                incident_type="NETWORK_SPIKE",
                metric_name=anomaly["metric"],
                severity="WARNING",
                message=anomaly["message"],
                actual_value=anomaly["actual_value"],
                threshold_value=anomaly["baseline_average"]
            )

        # Detect unexpected TCP listening ports
        port_anomalies = detect_unexpected_ports(
            expected_ports={80, 443, 5000}
        )

        for anomaly in port_anomalies:
            record_incident(
                incident_type="UNEXPECTED_PORT",
                metric_name=f"port_{anomaly['port']}",
                severity="WARNING",
                message=anomaly["message"],
                actual_value=anomaly["port"],
                threshold_value=None
            )

        # Detect unusual process activity
        process_anomalies = detect_unusual_processes()

        for anomaly in process_anomalies:
            record_incident(
                incident_type="UNUSUAL_PROCESS",
                metric_name=f"process_{anomaly['pid']}",
                severity="WARNING",
                message=anomaly["message"],
                actual_value=max(
                    anomaly["cpu_percent"],
                    anomaly["memory_percent"]
                ),
                threshold_value=None
            )

        return current_net

    def _monitor_loop(self):

        # Prime CPU measurement and network counters
        psutil.cpu_percent(interval=None)
        previous_net = psutil.net_io_counters()
        previous_time = time.monotonic()

        while not self.stop_event.wait(2):

            try:
                current_time = time.monotonic()
                elapsed = current_time - previous_time

                if elapsed > 0:
                    previous_net = self._collect_metrics(
                        previous_net, elapsed
                    )

                previous_time = current_time

            except Exception as error:
                print(f"Monitoring error: {error}")

    def start(self):

        with self.lock:

            if self.is_running():
                return False

            self.stop_event.clear()

            self.thread = threading.Thread(
                target=self._monitor_loop,
                name="MonitorThread",
                daemon=True
            )

            self.thread.start()

            self._log_event(
                "MONITOR_START",
                "Monitoring system started."
            )

            return True

    def stop(self):

        with self.lock:

            if not self.is_running():
                return False

            self.stop_event.set()
            thread = self.thread

        thread.join(timeout=5)

        if thread.is_alive():
            return False

        with self.lock:
            self.thread = None

            self._log_event(
                "MONITOR_STOP",
                "Monitoring system stopped."
            )

        return True


# Create a shared monitoring controller
monitor_controller = MonitorController()
