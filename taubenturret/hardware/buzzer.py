# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""Active piezo buzzer controller used as a freeze-safe fallback deterrent below FROST_TEMP_C."""

from __future__ import annotations

import logging
import threading
import time

from taubenturret import config
from taubenturret.hardware.relay import Relay

logger = logging.getLogger(__name__)


class BuzzerController:
    """Drives a 3.3V/5V active piezo buzzer module in short startling pulse patterns."""

    def __init__(self, enabled: bool | None = None) -> None:
        self.enabled = config.BUZZER_ENABLED if enabled is None else enabled
        self._output: Relay | None = None
        self._lock = threading.Lock()
        self._last_trigger: float = 0.0
        self._stop_event = threading.Event()
        self._active_thread: threading.Thread | None = None

        if self.enabled:
            try:
                self._output = Relay(
                    pin=config.BUZZER_GPIO_PIN,
                    active_high=config.BUZZER_HIGH_ACTIVE,
                    initial_value=False,
                    consumer="taubenturret-buzzer",
                )
                logger.info(f"Frost-fallback piezo buzzer initialized on GPIO {config.BUZZER_GPIO_PIN}.")
            except Exception:
                logger.exception("Failed to initialize piezo buzzer GPIO; disabling buzzer fallback.")
                self.enabled = False

    def buzz(self) -> bool:
        """Fire an asynchronous startling beep burst if cooldown has elapsed."""
        if not self.enabled or self._output is None:
            return False

        now = time.monotonic()
        with self._lock:
            if (now - self._last_trigger) < config.WG_FIRE_COOLDOWN:
                return False
            self._last_trigger = now

        logger.info("Frost mode: sounding piezo buzzer deterrent!")
        t = threading.Thread(target=self._run_pattern, name="buzzer-burst", daemon=True)
        self._active_thread = t
        t.start()
        return True

    def _run_pattern(self) -> None:
        if self._output is None:
            return
        try:
            for idx in range(config.BUZZER_PATTERN_PULSES):
                if self._stop_event.is_set():
                    break
                self._output.on()
                if self._stop_event.wait(config.BUZZER_PULSE_ON_SEC):
                    break
                self._output.off()
                if idx < config.BUZZER_PATTERN_PULSES - 1 and self._stop_event.wait(config.BUZZER_PULSE_OFF_SEC):
                    break
        finally:
            self._output.off()

    def close(self) -> None:
        self._stop_event.set()
        if self._active_thread and self._active_thread.is_alive():
            self._active_thread.join(timeout=1.0)
        if self._output:
            self._output.close()
            self._output = None
