import socket
from typing import Any


def validate_port(raw_port: Any) -> tuple[bool, int | None, str]:
    """Validate a port number (1-65535). Rejects booleans and out-of-range values."""
    if isinstance(raw_port, bool):
        return False, None, "Boolean is not a valid port"

    if isinstance(raw_port, int):
        port_num = raw_port
    elif isinstance(raw_port, str):
        stripped = raw_port.strip()
        if not stripped.isdigit():
            return False, None, f"Non-numeric port '{raw_port}'"
        port_num = int(stripped)
    else:
        return False, None, f"Unsupported port type '{type(raw_port).__name__}'"

    if 1 <= port_num <= 65535:
        return True, port_num, "Valid port"
    return False, None, f"Port {port_num} out of range (1-65535)"


def check_single_port(
    raw_port: Any,
    host: str = "127.0.0.1",
    timeout: float = 0.5,
) -> dict[str, Any]:
    """Validate and test a single local TCP port."""
    is_valid, port_num, reason = validate_port(raw_port)
    if not is_valid or port_num is None:
        return {
            "host": host,
            "port": None,
            "raw_port": raw_port,
            "status": "invalid",
            "detail": reason,
        }

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            result_code = sock.connect_ex((host, port_num))
            if result_code == 0:
                return {
                    "host": host,
                    "port": port_num,
                    "raw_port": raw_port,
                    "status": "open",
                    "detail": f"TCP port {port_num} accepted connection on {host}",
                }
            return {
                "host": host,
                "port": port_num,
                "raw_port": raw_port,
                "status": "closed",
                "detail": f"TCP port {port_num} closed/unreachable (code {result_code})",
            }
    except OSError as exc:
        return {
            "host": host,
            "port": port_num,
            "raw_port": raw_port,
            "status": "closed",
            "detail": f"Socket error on port {port_num}: {exc}",
        }


def scan_ports(
    ports: list[Any],
    host: str = "127.0.0.1",
    timeout: float = 0.5,
) -> list[dict[str, Any]]:
    """Scan a list of ports on the local host."""
    return [check_single_port(p, host=host, timeout=timeout) for p in ports]


def display_port_results(results: list[dict[str, Any]]) -> None:
    """Print a clear status table to the terminal."""
    print(f"{'HOST':<15} {'PORT':<8} {'STATUS':<10} {'DETAIL'}")
    print("-" * 72)
    for item in results:
        port_display = str(item["port"]) if item["port"] is not None else str(item["raw_port"])
        print(
            f"{item['host']:<15} {port_display:<8} {item['status'].upper():<10} {item['detail']}"
        )
