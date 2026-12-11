import time
from typing import Optional
from network_traffic_db import save_traffic_measurement


class NetworkTrafficMonitor:
    def __init__(self, interface: Optional[str] = None, db_path: str = "monitor.db"):
        self.interface = interface
        self.db_path = db_path
        self._prev_rx_bytes: Optional[int] = None
        self._prev_tx_bytes: Optional[int] = None
        self._prev_time: Optional[float] = None

    @staticmethod
    def read_proc_net_dev() -> dict[str, tuple[int, int]]:
        counters: dict[str, tuple[int, int]] = {}
        with open("/proc/net/dev", "r", encoding="utf-8") as f:
            lines = f.readlines()[2:]  # Skip the 2 header lines
        for line in lines:
            if ":" not in line:
                continue
            iface, data = line.split(":", 1)
            iface = iface.strip()
            fields = data.split()
            if len(fields) >= 9:
                rx_bytes = int(fields[0])
                tx_bytes = int(fields[8])
                counters[iface] = (rx_bytes, tx_bytes)
        return counters

    def _select_interface(self, counters: dict[str, tuple[int, int]]) -> Optional[str]:
        if self.interface:
            return self.interface if self.interface in counters else None

        # Prefer active non-loopback interface with traffic, fallback to any non-lo, then lo
        non_lo = [name for name in counters if name != "lo"]
        for name in non_lo:
            rx, tx = counters[name]
            if rx > 0 or tx > 0:
                self.interface = name
                return name
        if non_lo:
            self.interface = non_lo[0]
            return self.interface
        if "lo" in counters:
            self.interface = "lo"
            return "lo"
        return None

    def sample(self, save_to_db: bool = True) -> dict:
        try:
            counters = self.read_proc_net_dev()
        except OSError as exc:
            result = {
                "interface": self.interface or "unknown",
                "rx_kbps": 0.0,
                "tx_kbps": 0.0,
                "rx_bytes": 0,
                "tx_bytes": 0,
                "status": f"unavailable: {exc}",
            }
            if save_to_db:
                return save_traffic_measurement(**result, db_path=self.db_path)
            return result

        iface = self._select_interface(counters)
        if not iface or iface not in counters:
            result = {
                "interface": self.interface or "none",
                "rx_kbps": 0.0,
                "tx_kbps": 0.0,
                "rx_bytes": 0,
                "tx_bytes": 0,
                "status": "unavailable: interface not found",
            }
            if save_to_db:
                return save_traffic_measurement(**result, db_path=self.db_path)
            return result

        now = time.monotonic()
        rx_bytes, tx_bytes = counters[iface]
        status = "ok"

        if self._prev_time is None or self._prev_rx_bytes is None or self._prev_tx_bytes is None:
            rx_kbps = 0.0
            tx_kbps = 0.0
            status = "baseline"
        else:
            elapsed = now - self._prev_time
            rx_diff = rx_bytes - self._prev_rx_bytes
            tx_diff = tx_bytes - self._prev_tx_bytes

            if elapsed <= 0 or rx_diff < 0 or tx_diff < 0:
                # Counter reset or clock anomaly
                rx_kbps = 0.0
                tx_kbps = 0.0
                status = "counter_reset"
            else:
                rx_kbps = (rx_diff / 1024.0) / elapsed
                tx_kbps = (tx_diff / 1024.0) / elapsed

        self._prev_rx_bytes = rx_bytes
        self._prev_tx_bytes = tx_bytes
        self._prev_time = now

        if save_to_db:
            return save_traffic_measurement(
                interface=iface,
                rx_kbps=rx_kbps,
                tx_kbps=tx_kbps,
                rx_bytes=rx_bytes,
                tx_bytes=tx_bytes,
                status=status,
                db_path=self.db_path,
            )

        return {
            "interface": iface,
            "rx_kbps": round(rx_kbps, 2),
            "tx_kbps": round(tx_kbps, 2),
            "rx_bytes": rx_bytes,
            "tx_bytes": tx_bytes,
            "status": status,
        }
