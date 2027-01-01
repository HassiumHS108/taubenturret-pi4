# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""Raspberry Pi 4 boot-time RAM verification, CPU thermal checks, and clip retention pruning."""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def get_total_ram_mb() -> int | None:
    """Read total physical RAM in MiB from /proc/meminfo."""
    meminfo = Path("/proc/meminfo")
    if not meminfo.exists():
        return None
    try:
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return kb // 1024
    except Exception:
        logger.debug("Could not read /proc/meminfo.", exc_info=True)
    return None


def get_cpu_temp_c() -> float | None:
    """Read SoC temperature in Celsius from Linux thermal_zone0."""
    thermal = Path("/sys/class/thermal/thermal_zone0/temp")
    if not thermal.exists():
        return None
    try:
        return int(thermal.read_text(encoding="utf-8").strip()) / 1000.0
    except Exception:
        return None


def check_system_health() -> None:
    """Log Pi 4 memory and thermal diagnostics at startup."""
    ram_mb = get_total_ram_mb()
    if ram_mb is not None:
        logger.info(f"System RAM detected: {ram_mb} MiB.")
        if ram_mb < 1500:
            logger.warning(
                "Low RAM detected (~1 GB Pi 4). Recommended .env tuning: "
                "AI_IMGSZ=320, RECORD_PREROLL_SECONDS=3, and consider a 1 GB swapfile."
            )
    cpu_temp = get_cpu_temp_c()
    if cpu_temp is not None:
        logger.info(f"Pi SoC temperature: {cpu_temp:.1f} °C.")
        if cpu_temp >= 75.0:
            logger.warning("Pi SoC temperature is high (>= 75 °C). Check heatsink/ventilation!")


def prune_old_recordings(directory: Path, max_files: int) -> int:
    """Keep only the newest `max_files` MP4 recordings (and their matching thumbnails)."""
    if max_files <= 0 or not directory.exists():
        return 0
    mp4s = sorted(directory.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for old_mp4 in mp4s[max_files:]:
        try:
            old_mp4.unlink(missing_ok=True)
            old_mp4.with_suffix(".jpg").unlink(missing_ok=True)
            removed += 1
        except OSError:
            logger.debug(f"Could not remove old recording {old_mp4}", exc_info=True)
    if removed:
        logger.info(f"Pruned {removed} old recording(s) to stay within RECORD_MAX_FILES={max_files}.")
    return removed
