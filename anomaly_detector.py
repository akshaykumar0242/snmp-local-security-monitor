
from statistics import mean, pstdev

import psutil

from db import get_recent_metrics


MIN_HISTORY = 10
HISTORY_LIMIT = 30


# Map metric names to their actual database columns
METRIC_COLUMNS = {
    "cpu": "cpu_usage",
    "ram": "ram_usage",
    "network_in": "network_in",
    "network_out": "network_out"
}


def compare_with_baseline(metric_name, current_value):
    """Compare a current reading against recent historical readings."""

    if current_value is None or metric_name not in METRIC_COLUMNS:
        return None

    history = get_recent_metrics(HISTORY_LIMIT)

    column = METRIC_COLUMNS[metric_name]

    historical_values = [
        row[column]
        for row in history
        if row[column] is not None
    ]

    if len(historical_values) < MIN_HISTORY:
        return None

    baseline_average = mean(historical_values)
    baseline_std = pstdev(historical_values)

    if baseline_std == 0:
        is_unusual = current_value > baseline_average
    else:
        is_unusual = (
            current_value > baseline_average + (3 * baseline_std)
        )

    return {
        "metric": metric_name,
        "current_value": current_value,
        "baseline_average": round(baseline_average, 2),
        "baseline_std": round(baseline_std, 2),
        "is_unusual": is_unusual
    }


def detect_network_spike(network_in, network_out):
    """Detect unusually high incoming or outgoing network traffic."""

    incidents = []

    # Check incoming network traffic
    incoming_result = compare_with_baseline(
        "network_in", network_in
    )

    if incoming_result and incoming_result["is_unusual"]:
        incidents.append({
            "metric": "network_in",
            "message": (
                f"Unusual incoming network spike detected: "
                f"{network_in:.2f} KB/s"
            ),
            "actual_value": network_in,
            "baseline_average": incoming_result["baseline_average"]
        })

    # Check outgoing network traffic
    outgoing_result = compare_with_baseline(
        "network_out", network_out
    )

    if outgoing_result and outgoing_result["is_unusual"]:
        incidents.append({
            "metric": "network_out",
            "message": (
                f"Unusual outgoing network spike detected: "
                f"{network_out:.2f} KB/s"
            ),
            "actual_value": network_out,
            "baseline_average": outgoing_result["baseline_average"]
        })

    return incidents


def detect_unexpected_ports(expected_ports=None):
    """
    Detect unexpected TCP listening ports and identify
    the processes responsible for them.
    """

    if expected_ports is None:
        expected_ports = set()

    expected_ports = set(expected_ports)

    unexpected_ports = []
    detected = set()

    connections = psutil.net_connections(kind="tcp")

    for connection in connections:

        if connection.status != psutil.CONN_LISTEN:
            continue

        if not connection.laddr:
            continue

        port = connection.laddr.port
        pid = connection.pid

        if port in expected_ports:
            continue

        # Avoid duplicate port/process entries
        identifier = (port, pid)

        if identifier in detected:
            continue

        detected.add(identifier)

        # Identify the process
        try:
            process_name = (
                psutil.Process(pid).name() if pid else "Unknown"
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            process_name = "Unknown"

        unexpected_ports.append({
            "port": port,
            "pid": pid,
            "process": process_name,
            "message": (
                f"Unexpected TCP listening port detected: {port} "
                f"(Process: {process_name}, PID: {pid})"
            )
        })

    return unexpected_ports


def detect_unusual_processes(
    cpu_threshold=80,
    memory_threshold=50
):
    """Detect processes with unusually high CPU or memory usage."""

    unusual_processes = []

    for process in psutil.process_iter(
        ["pid", "name", "cpu_percent", "memory_percent"]
    ):
        try:
            info = process.info

            cpu = info["cpu_percent"] or 0
            memory = info["memory_percent"] or 0

            if cpu >= cpu_threshold or memory >= memory_threshold:
                unusual_processes.append({
                    "pid": info["pid"],
                    "process": info["name"],
                    "cpu_percent": cpu,
                    "memory_percent": round(memory, 2),
                    "message": (
                        f"Unusual process activity: {info['name']} "
                        f"(PID: {info['pid']}), "
                        f"CPU: {cpu}%, Memory: {memory:.2f}%"
                    )
                })

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return unusual_processes
