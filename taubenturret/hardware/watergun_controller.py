# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Hardware controller for the electric watergun trigger relay."""

from __future__ import annotations

import logging
import time
from threading import Timer

from taubenturret import config
from taubenturret.hardware.relay import Relay

logger = logging.getLogger(__name__)


class WatergunController:
    """Controls the relay wired across the AJT108 electric water gun trigger switch."""

    def __init__(self) -> None:
        self.relay = Relay(
            pin=config.WG_RELAY_GPIO_PIN,
            active_high=config.WG_RELAY_HIGH_ACTIVE,
            initial_value=False,
            consumer="taubenturret-watergun",
        )
        self.t_last_shot: float = 0.0
        self.timer: Timer | None = None

    def fire(self) -> bool:
        """Close the trigger relay briefly if cooldown has elapsed. Returns True if fired."""
        now = time.monotonic()
        if self.t_last_shot > 0 and (now - self.t_last_shot) < config.WG_FIRE_COOLDOWN:
            return False
        self.t_last_shot = now
        self.relay.on()
        logger.info(f"Fire watergun ({config.WG_FIRE_DURATION:.2f}s burst)!")
        self.timer = Timer(config.WG_FIRE_DURATION, self.relay.off)
        self.timer.start()
        return True

    def close(self) -> None:
        if self.timer is not None:
            self.timer.cancel()
        self.relay.close()
