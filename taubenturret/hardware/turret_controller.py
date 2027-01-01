# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Coordinates pan/tilt servos, watergun relay, and frost-mode buzzer fallback."""

from __future__ import annotations

import logging
from threading import Timer

from taubenturret import config
from taubenturret.hardware.buzzer import BuzzerController
from taubenturret.hardware.smooth_servo import SmoothServo
from taubenturret.hardware.watergun_controller import WatergunController

logger = logging.getLogger(__name__)


class TurretController:
    """Controls physical aiming and dispatches either water bursts or frost-safe buzzer pulses."""

    def __init__(self) -> None:
        self.watergun = WatergunController()
        self.buzzer = BuzzerController()

        self.servo_pan = SmoothServo(
            pwm_channel=config.SERVO_PAN_PIN,
            min_angle=config.SERVO_PAN_MIN_ANGLE,
            max_angle=config.SERVO_PAN_MAX_ANGLE,
            min_pulse_width=config.SERVO_PAN_MIN_PULSEWIDTH,
            max_pulse_width=config.SERVO_PAN_MAX_PULSEWIDTH,
            speed=config.SERVO_PAN_SPEED,
            initial_angle=config.TURRET_PARK_PAN + config.SERVO_PAN_MIDPOINT,
        )
        self.servo_tilt = SmoothServo(
            pwm_channel=config.SERVO_TILT_PIN,
            min_angle=config.SERVO_TILT_MIN_ANGLE,
            max_angle=config.SERVO_TILT_MAX_ANGLE,
            min_pulse_width=config.SERVO_TILT_MIN_PULSEWIDTH,
            max_pulse_width=config.SERVO_TILT_MAX_PULSEWIDTH,
            speed=config.SERVO_TILT_SPEED,
            initial_angle=config.TURRET_PARK_TILT + config.SERVO_TILT_MIDPOINT,
        )

        self.release_timer: Timer | None = None
        self.firing_timer: Timer | None = None

        if config.TURRET_PARK_DETACH:
            self.release_timer = Timer(3.0, self.release_servos)
            self.release_timer.start()

    def aim_at(self, phi: float, theta: float) -> float:
        """Sweep pan/tilt servos smoothly to (phi, theta) degrees and return travel time in seconds."""
        phi_clamped = max(min(phi, config.TURRET_MAX_PAN), config.TURRET_MIN_PAN)
        theta_clamped = max(min(theta, config.TURRET_MAX_TILT), config.TURRET_MIN_TILT)

        pan_target = phi_clamped + config.SERVO_PAN_MIDPOINT
        tilt_target = theta_clamped + config.SERVO_TILT_MIDPOINT
        logger.debug(f"Targeting phi={phi_clamped:.2f}°, theta={theta_clamped:.2f}°")

        cur_pan = self.servo_pan.angle if self.servo_pan.angle is not None else (config.TURRET_PARK_PAN + config.SERVO_PAN_MIDPOINT)
        cur_tilt = self.servo_tilt.angle if self.servo_tilt.angle is not None else (config.TURRET_PARK_TILT + config.SERVO_TILT_MIDPOINT)

        t_travel = (
            max(
                abs(pan_target - cur_pan) / config.SERVO_PAN_SPEED,
                abs(tilt_target - cur_tilt) / config.SERVO_TILT_SPEED,
            )
            + 0.25
        )

        self.servo_pan.target_angle = pan_target
        self.servo_tilt.target_angle = tilt_target
        return t_travel

    def fire_at(self, phi: float, theta: float, frost_mode: bool = False) -> str:
        """
        Aim at (phi, theta) and trigger either watergun or frost-mode buzzer.

        Returns the action mode taken: 'water', 'buzzer', or 'frost_paused'.
        """
        if self.release_timer:
            self.release_timer.cancel()
        if self.firing_timer:
            self.firing_timer.cancel()

        if frost_mode:
            # In freezing temperatures, never actuate the water pump; sound buzzer immediately
            if self.buzzer.enabled:
                self.buzzer.buzz()
                return "buzzer"
            logger.info("Frost guard active and buzzer disabled; skipping fire.")
            return "frost_paused"

        t_wait = self.aim_at(phi, theta)
        self.firing_timer = Timer(t_wait, self.watergun.fire)
        self.firing_timer.start()
        return "water"

    def test_water(self) -> bool:
        """Manual water test pulse (used only by --calibrate UI)."""
        return self.watergun.fire()

    def test_buzzer(self) -> bool:
        """Manual buzzer test pulse (used only by --calibrate UI)."""
        return self.buzzer.buzz()

    def park(self, detach: bool = True) -> None:
        """Return the turret to park position and optionally detach PWM."""
        if self.release_timer:
            self.release_timer.cancel()
        if self.firing_timer:
            self.firing_timer.cancel()

        self.servo_pan.target_angle = config.TURRET_PARK_PAN + config.SERVO_PAN_MIDPOINT
        self.servo_tilt.target_angle = config.TURRET_PARK_TILT + config.SERVO_TILT_MIDPOINT
        if detach:
            self.release_timer = Timer(4.0, self.release_servos)
            self.release_timer.start()
        logger.debug("Turret parked.")

    def release_servos(self) -> None:
        """Stop sending PWM pulses to save power and keep servos cool."""
        if self.release_timer:
            self.release_timer.cancel()
        self.servo_pan.detach()
        self.servo_tilt.detach()
        logger.debug("Servos released.")

    def close(self) -> None:
        self.release_servos()
        self.watergun.close()
        self.buzzer.close()
        self.servo_pan.close()
        self.servo_tilt.close()
