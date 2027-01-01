# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""Normalized polygon target-zone mask to keep firing strictly inside the balcony."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from taubenturret import config

logger = logging.getLogger(__name__)


def point_in_polygon(x: float, y: float, polygon: list[tuple[float, float]]) -> bool:
    """
    Ray-casting point-in-polygon test.

    Returns True if (x, y) lies inside (or on an edge of) the polygon.
    """
    n = len(polygon)
    if n < 3:
        return True  # No valid polygon configured -> allow full frame

    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


class TargetZoneMask:
    """Stores a normalized polygon [0..1, 0..1] defining the allowed firing zone."""

    def __init__(self, path: Path | None = None, points: list[tuple[float, float]] | None = None) -> None:
        self.path = path or config.TARGET_ZONE_FILE
        self.points: list[tuple[float, float]] = []
        if points is not None:
            self.points = [(float(px), float(py)) for px, py in points]
        else:
            self.load()

    @property
    def is_configured(self) -> bool:
        return len(self.points) >= 3

    def load(self) -> bool:
        """Load polygon points from JSON file if it exists."""
        if not self.path.exists():
            logger.warning(
                f"Target zone file '{self.path}' not found — full camera frame is active. "
                "Run `taubenturret --calibrate` to restrict firing to your balcony."
            )
            self.points = []
            return False

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            raw_points = data.get("polygon", [])
            parsed = [(float(p[0]), float(p[1])) for p in raw_points if len(p) == 2]
            if len(parsed) >= 3:
                self.points = parsed
                logger.info(f"Loaded target zone mask ({len(self.points)} vertices) from {self.path}.")
                return True
            logger.warning(f"Target zone file '{self.path}' has fewer than 3 vertices; ignoring.")
            self.points = []
        except Exception:
            logger.exception(f"Failed to load target zone file '{self.path}'.")
            self.points = []
        return False

    def save(self, normalized_points: list[tuple[float, float]]) -> None:
        """Persist normalized [0..1] polygon vertices to disk."""
        cleaned = [(max(0.0, min(1.0, float(x))), max(0.0, min(1.0, float(y)))) for x, y in normalized_points]
        self.points = cleaned
        payload = {"polygon": [[round(x, 5), round(y, 5)] for x, y in cleaned]}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        logger.info(f"Saved target zone mask ({len(cleaned)} vertices) to {self.path}.")

    def contains_pixel(self, x: float, y: float, frame_res: tuple[int, int]) -> bool:
        """Check whether an absolute pixel coordinate (x, y) falls inside the allowed target zone."""
        if not self.is_configured:
            return True
        w, h = frame_res
        if w <= 0 or h <= 0:
            return False
        return point_in_polygon(x / w, y / h, self.points)

    def to_pixel_points(self, frame_res: tuple[int, int]) -> list[tuple[int, int]]:
        """Convert normalized vertices to integer pixel coordinates for drawing overlays."""
        w, h = frame_res
        return [(int(round(px * w)), int(round(py * h))) for px, py in self.points]
