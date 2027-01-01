# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Control a digital GPIO output pin via libgpiod v2 (Pi 4 & Pi 5 compatible)."""

from __future__ import annotations

import logging

from taubenturret import config

try:
    import gpiod
    from gpiod.line import Direction, Value
except ImportError:
    gpiod = None
    Direction = None
    Value = None

logger = logging.getLogger(__name__)


class Relay:
    """Controls a single GPIO output line using python3-libgpiod (v2 API)."""

    def __init__(
        self,
        pin: int,
        active_high: bool = True,
        initial_value: bool = False,
        consumer: str = "taubenturret-relay",
    ) -> None:
        if gpiod is None:
            msg = "The 'gpiod' library is not installed. Run: sudo apt install python3-libgpiod"
            raise ImportError(msg)

        self.pin = pin
        self.request: gpiod.LineRequest | None = None
        self._chip: gpiod.Chip | None = None

        chip_paths: list[str] = []
        if config.GPIO_CHIP:
            chip_paths.append(config.GPIO_CHIP)
        # Pi 4 header GPIO is /dev/gpiochip0; Pi 5 header GPIO is /dev/gpiochip4
        chip_paths.extend(["/dev/gpiochip4", "/dev/gpiochip0"])

        seen: set[str] = set()
        for path in chip_paths:
            if path in seen:
                continue
            seen.add(path)
            if gpiod.is_gpiochip_device(path):
                try:
                    self._chip = gpiod.Chip(path)
                    logger.debug(f"Opened GPIO chip {path} for pin {pin} ({consumer}).")
                    break
                except PermissionError:
                    logger.warning(f"Permission denied for {path}. Add user to 'gpio' group.")
                except Exception:
                    logger.warning(f"Could not open {path}. Skipping.", exc_info=True)

        if not self._chip:
            msg = "Could not open any GPIO chip (/dev/gpiochip0 or /dev/gpiochip4). Check permissions."
            raise RuntimeError(msg)

        try:
            self.request = self._chip.request_lines(
                consumer=consumer,
                config={
                    self.pin: gpiod.LineSettings(
                        direction=Direction.OUTPUT,
                        output_value=Value.ACTIVE if initial_value else Value.INACTIVE,
                        active_low=not active_high,
                    )
                },
            )
        except Exception:
            logger.exception(f"Failed to request GPIO pin {self.pin} via gpiod.")
            self._chip.close()
            raise

    def on(self) -> None:
        if self.request:
            self.request.set_value(self.pin, Value.ACTIVE)

    def off(self) -> None:
        if self.request:
            self.request.set_value(self.pin, Value.INACTIVE)

    def close(self) -> None:
        if self.request:
            self.off()
            self.request.close()
            self.request = None
        if self._chip:
            self._chip.close()
            self._chip = None
