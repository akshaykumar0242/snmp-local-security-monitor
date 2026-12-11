
import json
import subprocess
import re


def get_gpu_metrics():
    """
    Detect GPUs and collect utilization and dedicated memory
    usage through Windows performance counters.

    Works independently of NVIDIA-specific tools.
    """

    result = {
        "gpu_names": [],
        "gpu_utilization": None,
        "gpu_memory_used": None,
        "gpu_memory_total": None
    }

    powershell_script = r"""
    $gpuNames = @()
    $utilization = $null
    $memoryUsed = $null

    # Detect installed graphics adapters
    try {
        $gpuNames = @(
            Get-CimInstance Win32_VideoController |
            Select-Object -ExpandProperty Name
        )
    }
    catch {}

    # Read GPU engine utilization
    try {
        $samples = (
            Get-Counter '\GPU Engine(*)\Utilization Percentage' `
                -ErrorAction Stop
        ).CounterSamples

        $groups = @{}

        foreach ($sample in $samples) {
            $key = $sample.InstanceName -replace '^pid_\d+_', ''

            if (-not $groups.ContainsKey($key)) {
                $groups[$key] = 0.0
            }

            $groups[$key] += $sample.CookedValue
        }

        if ($groups.Count -gt 0) {
            $utilization = [math]::Min(
                100,
                [math]::Round(
                    ($groups.Values | Measure-Object -Maximum).Maximum,
                    2
                )
            )
        }
    }
    catch {}

    # Read dedicated GPU memory usage
    try {
        $memorySamples = (
            Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' `
                -ErrorAction Stop
        ).CounterSamples

        if ($memorySamples.Count -gt 0) {
            $memoryBytes = (
                $memorySamples |
                Measure-Object -Property CookedValue -Sum
            ).Sum

            $memoryUsed = [math]::Round(
                $memoryBytes / 1MB,
                2
            )
        }
    }
    catch {}

    [PSCustomObject]@{
        gpu_names = @($gpuNames)
        gpu_utilization = $utilization
        gpu_memory_used = $memoryUsed
        gpu_memory_total = $null
    } | ConvertTo-Json -Compress -Depth 3
    """

    try:
        process = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                powershell_script
            ],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )

        if process.returncode != 0 or not process.stdout.strip():
            return result

        data = json.loads(process.stdout.strip())

        result["gpu_names"] = data.get("gpu_names") or []
        result["gpu_utilization"] = data.get("gpu_utilization")
        result["gpu_memory_used"] = data.get("gpu_memory_used")
        result["gpu_memory_total"] = data.get("gpu_memory_total")

    except (
        subprocess.TimeoutExpired,
        subprocess.SubprocessError,
        json.JSONDecodeError,
        OSError,
        ValueError
    ):
        pass

    return result
