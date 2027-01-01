# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""DS18B20 1-Wire outdoor temperature reader and frost guard for German winter operation."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from taubenturret import config

logger = logging.getLogger(__name__)

W1_BASE_DIR = Path("/sys/bus/w1/devices")


def parse_w1_slave(raw_text: str) -> float | None:
    """
    Parse Linux 1-Wire DS18B20 `w1_slave` sysfs text into Celsius.

    Example content:
        a3 01 4b 46 7f ff 0c 10 1c : crc=1c YES
        a3 01 4b 46 7f ff 0c 10 1c t=26187
    """
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if len(lines) < 2 or not lines[0].endswith("YES"):
        return None
    marker = "t="
    pos = lines[1].find(marker)
    if pos == -1:
        return None
    try:
        milli_c = int(lines[1][pos + len(marker) :])
        temp_c = milli_c / 1000.0
        # Sanity bounds for DS18B20 (-55..+125 °C); 85.0 °C is power-on reset glitch
        if temp_c < -55.0 or temp_c > 125.0 or abs(temp_c - 85.0) < 1e-6:
            return None
        return temp_c
    except ValueError:
        return None


class FrostGuard:
    """
    Background-polled DS18B20 sensor monitor.

    Prevents water gun firing below `FROST_TEMP_C` (default 2.0 °C) so the AJT108
    pump and tubing don't freeze and crack in German winter weather.
    """

    def __init__(
        self,
        enabled: bool | None = None,
        frost_temp_c: float | None = None,
        poll_interval: float | None = None,
        fail_safe: bool | None = None,
        w1_base_dir: Path = W1_BASE_DIR,
        start_polling: bool = True,
    ) -> None:
        self.enabled = config.FROST_GUARD_ENABLED if enabled is None else enabled
        self.frost_temp_c = config.FROST_TEMP_C if frost_temp_c is None else frost_temp_c
        self.poll_interval = config.TEMP_POLL_INTERVAL if poll_interval is None else poll_interval
        self.fail_safe = config.FROST_FAIL_SAFE if fail_safe is None else fail_safe
        self.w1_base_dir = w1_base_dir

        self._lock = threading.Lock()
        self._temperature_c: float | None = None
        self._sensor_path: Path | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        if self.enabled:
            self._discover_sensor()
            self.poll_once()
            if start_polling:
                self._thread = threading.Thread(target=self._poll_loop, name="ds18b20-poller", daemon=True)
                self._thread.start()

    def _discover_sensor(self) -> Path | None:
        if not self.w1_base_dir.exists():
            return None
        matches = sorted(self.w1_base_dir.glob("28-*"))
        if matches:
            self._sensor_path = matches[0] / "w1_slave"
            logger.info(f"Found DS18B20 temperature sensor: {matches[0].name}")
            return self._sensor_path
        return None

    def poll_once(self) -> float | None:
        """Read the sensor once and update cached temperature."""
        if not self.enabled:
            return None

        if self._sensor_path is None or not self._sensor_path.exists():
            self._discover_sensor()

        if self._sensor_path is None or not self._sensor_path.exists():
            with self._lock:
                self._temperature_c = None
            logger.warning(
                "DS18B20 sensor not found under /sys/bus/w1/devices/28-*. "
                "Verify `dtoverlay=w1-gpio` in /boot/firmware/config.txt and 4.7k pull-up wiring."
            )
            return None

        try:
            raw = self._sensor_path.read_text(encoding="utf-8")
            temp = parse_w1_slave(raw)
        except OSError:
            logger.debug("Error reading DS18B20 w1_slave.", exc_info=True)
            temp = None

        with self._lock:
            self._temperature_c = temp

        if temp is not None:
            logger.debug(f"Outdoor DS18B20 temperature: {temp:.2f} °C")
        return temp

    def _poll_loop(self) -> None:
        while not self._stop_event.wait(self.poll_interval):
            self.poll_once()

    @property
    def temperature_c(self) -> float | None:
        with self._lock:
            return self._temperature_c

    @property
    def is_frost(self) -> bool:
        """Return True if water firing must be blocked due to freezing conditions."""
        if not self.enabled:
            return False
        temp = self.temperature_c
        if temp is None:
            return self.fail_safe
        return temp <= self.frost_temp_c

    def close(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
