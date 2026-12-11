import os
import time
from pathlib import Path
from typing import Any


def _read_total_cpu_jiffies() -> int:
    with open("/proc/stat", "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("cpu "):
                parts = [int(val) for val in line.split()[1:]]
                return sum(parts)
    return 0


def _read_mem_total_kb() -> int:
    with open("/proc/meminfo", "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("MemTotal:"):
                return int(line.split()[1])
    return 1


def _parse_proc_stat(pid_dir: Path) -> tuple[str, int, int] | None:
    stat_path = pid_dir / "stat"
    try:
        raw = stat_path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None

    # Process name is enclosed in parentheses: "<pid> (<comm>) <state> ..."
    left_paren = raw.find("(")
    right_paren = raw.rfind(")")
    if left_paren == -1 or right_paren == -1 or right_paren <= left_paren:
        return None

    comm = raw[left_paren + 1 : right_paren]
    rest = raw[right_paren + 2 :].split()
    # In /proc/<pid>/stat, field 1 is state; utime is field 14 (index 11 in rest)
    # and stime is field 15 (index 12 in rest).
    if len(rest) <= 12:
        return None

    try:
        utime = int(rest[11])
        stime = int(rest[12])
    except ValueError:
        return None

    return comm, utime, stime


def _read_rss_kb(pid_dir: Path) -> int:
    status_path = pid_dir / "status"
    try:
        for line in status_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except (OSError, ValueError):
        pass
    return 0


def _read_cmdline(pid_dir: Path, fallback_name: str) -> str:
    cmdline_path = pid_dir / "cmdline"
    try:
        raw_bytes = cmdline_path.read_bytes()
        if not raw_bytes:
            return fallback_name
        parts = [p.decode("utf-8", errors="replace") for p in raw_bytes.split(b"\x00") if p]
        return " ".join(parts) if parts else fallback_name
    except OSError:
        return fallback_name


def enumerate_processes(proc_root: Path = Path("/proc")) -> dict[int, dict[str, Any]]:
    """Enumerate running PIDs and read static/counter fields from /proc."""
    procs: dict[int, dict[str, Any]] = {}
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return procs

    for entry in entries:
        if not entry.is_dir() or not entry.name.isdigit():
            continue
        pid = int(entry.name)
        parsed = _parse_proc_stat(entry)
        if parsed is None:
            continue

        comm, utime, stime = parsed
        rss_kb = _read_rss_kb(entry)
        cmdline = _read_cmdline(entry, comm)
        procs[pid] = {
            "pid": pid,
            "name": comm,
            "proc_jiffies": utime + stime,
            "rss_kb": rss_kb,
            "cmdline": cmdline,
        }
    return procs


def flag_abnormal_process(
    cpu_percent: float,
    mem_percent: float,
    cpu_threshold: float = 25.0,
    mem_threshold: float = 10.0,
) -> tuple[bool, str]:
    reasons: list[str] = []
    if cpu_percent >= cpu_threshold:
        reasons.append(f"CPU {cpu_percent:.1f}% >= {cpu_threshold:.1f}%")
    if mem_percent >= mem_threshold:
        reasons.append(f"MEM {mem_percent:.1f}% >= {mem_threshold:.1f}%")
    if reasons:
        return True, "; ".join(reasons)
    return False, "Normal usage"


def collect_process_metrics(
    sample_interval: float = 0.25,
    cpu_threshold: float = 25.0,
    mem_threshold: float = 10.0,
) -> list[dict[str, Any]]:
    """Sample CPU and memory usage across running processes and flag heavy ones."""
    mem_total_kb = max(_read_mem_total_kb(), 1)
    num_cpus = max(os.cpu_count() or 1, 1)

    total_jiffies_1 = _read_total_cpu_jiffies()
    procs_1 = enumerate_processes()

    time.sleep(max(sample_interval, 0.05))

    total_jiffies_2 = _read_total_cpu_jiffies()
    procs_2 = enumerate_processes()

    delta_total = max(total_jiffies_2 - total_jiffies_1, 1)
    results: list[dict[str, Any]] = []

    for pid, p2 in procs_2.items():
        rss_kb = p2["rss_kb"]
        mem_percent = (rss_kb / mem_total_kb) * 100.0

        if pid in procs_1:
            delta_proc = max(p2["proc_jiffies"] - procs_1[pid]["proc_jiffies"], 0)
            cpu_percent = (delta_proc / delta_total) * 100.0 * num_cpus
        else:
            cpu_percent = 0.0

        is_abnormal, reason = flag_abnormal_process(
            cpu_percent=cpu_percent,
            mem_percent=mem_percent,
            cpu_threshold=cpu_threshold,
            mem_threshold=mem_threshold,
        )

        results.append(
            {
                "pid": pid,
                "name": p2["name"],
                "cpu_percent": round(cpu_percent, 2),
                "mem_percent": round(mem_percent, 2),
                "rss_kb": rss_kb,
                "is_abnormal": is_abnormal,
                "flag_reason": reason,
                "cmdline": p2["cmdline"][:120],
            }
        )

    results.sort(
        key=lambda item: (item["cpu_percent"] + item["mem_percent"], item["cpu_percent"]),
        reverse=True,
    )
    return results


def display_processes(processes: list[dict[str, Any]], limit: int = 15) -> None:
    """Display active processes and their resource usage in a table."""
    print(f"{'PID':<7} {'NAME':<18} {'CPU%':<7} {'MEM%':<7} {'STATUS':<10} {'CMDLINE'}")
    print("-" * 86)
    for item in processes[:limit]:
        status = "ABNORMAL" if item["is_abnormal"] else "NORMAL"
        print(
            f"{item['pid']:<7} {item['name'][:18]:<18} "
            f"{item['cpu_percent']:<7.2f} {item['mem_percent']:<7.2f} "
            f"{status:<10} {item['cmdline'][:38]}"
        )
