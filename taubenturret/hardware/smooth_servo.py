# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Thread-safe wrapper around rpi_hardware_pwm to enforce smooth servo sweeps."""

from __future__ import annotations

import logging
import time
from threading import Lock, Thread
from typing import Any

from rpi_hardware_pwm import HardwarePWM

logger = logging.getLogger(__name__)


class SmoothServo:
    """Smoothly interpolates pan/tilt motion using Raspberry Pi hardware PWM (GPIO 18/19)."""

    def __init__(
        self,
        pwm_channel: int,
        min_angle: float = -90.0,
        max_angle: float = 90.0,
        min_pulse_width: float = 0.0005,
        max_pulse_width: float = 0.0025,
        frame_width: float = 0.02,
        speed: float = 90.0,
        update_interval: float = 0.02,
        tolerance: float = 0.5,
        initial_angle: float | None = None,
        **kwargs: Any,
    ) -> None:
        channel_request = int(pwm_channel)
        pwm_map = {12: 0, 18: 0, 40: 0, 52: 0, 13: 1, 19: 1, 41: 1, 45: 1, 53: 1}
        if channel_request in pwm_map:
            self.pwm_channel: int = pwm_map[channel_request]
        elif channel_request in (0, 1):
            self.pwm_channel = channel_request
        else:
            msg = f"BCM pin {channel_request} does not support Hardware PWM (use 18/12 for PWM0, 19/13 for PWM1)."
            raise ValueError(msg)

        self.min_angle = min_angle
        self.max_angle = max_angle
        self.min_pulse_width = min_pulse_width
        self.max_pulse_width = max_pulse_width
        self.frame_width = frame_width

        self.active = False
        self.speed = speed
        self.update_interval = update_interval
        self.tolerance = tolerance
        self._lock = Lock()

        hz = int(1.0 / self.frame_width)
        self.pwm = HardwarePWM(pwm_channel=self.pwm_channel, hz=hz)
        self.pwm.start(0)
        self._is_limp = True

        self._target_angle: float | None = initial_angle
        self._current_angle: float | None = None
        self.last_known_angle: float | None = initial_angle
        self.max_step_size: float = self.speed * self.update_interval

        if initial_angle is not None:
            self.angle = initial_angle

    @property
    def angle(self) -> float | None:
        return self._current_angle

    @angle.setter
    def angle(self, new_angle: float | None) -> None:
        if new_angle is None:
            self.detach()
            return

        lower_bound = min(self.min_angle, self.max_angle)
        upper_bound = max(self.min_angle, self.max_angle)
        new_angle = max(lower_bound, min(upper_bound, new_angle))

        angle_range = self.max_angle - self.min_angle
        pulse_width_range = self.max_pulse_width - self.min_pulse_width
        pulse_width = (
            self.min_pulse_width + (new_angle - self.min_angle) * pulse_width_range / angle_range
            if angle_range != 0
            else self.min_pulse_width
        )

        duty_cycle = (pulse_width / self.frame_width) * 100.0
        self._is_limp = False
        self.pwm.change_duty_cycle(duty_cycle)
        self._current_angle = new_angle

    def detach(self) -> None:
        with self._lock:
            self._target_angle = None
        self.pwm.change_duty_cycle(0)
        self._is_limp = True
        self._current_angle = None

    @property
    def target_angle(self) -> float | None:
        with self._lock:
            return self._target_angle

    @target_angle.setter
    def target_angle(self, angle: float | None) -> None:
        with self._lock:
            self._target_angle = angle
            if self.active:
                return
            self.active = True
            Thread(target=self._update_loop, daemon=True).start()

    def _update_loop(self) -> None:
        while True:
            t_start = time.time()
            with self._lock:
                target = self._target_angle

            try:
                if target is None:
                    self.angle = None
                elif self.last_known_angle is None:
                    self.angle = target
                    self.last_known_angle = target
                else:
                    delta = target - self.last_known_angle
                    if abs(delta) > self.max_step_size:
                        delta = self.max_step_size if delta > 0 else -self.max_step_size
                    new_angle = self.last_known_angle + delta
                    self.angle = new_angle
                    self.last_known_angle = new_angle
            except Exception:
                logger.exception("Failed to update servo.")

            with self._lock:
                if self._target_angle == target and (
                    target is None
                    or (self.last_known_angle is not None and abs(target - self.last_known_angle) <= self.tolerance)
                ):
                    self.active = False
                    break

            dt = self.update_interval - (time.time() - t_start)
            if dt > 0:
                time.sleep(dt)

    def close(self) -> None:
        self.pwm.stop()
