# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""Pure-Python daylight scheduler using NOAA solar elevation equations."""

from __future__ import annotations

import datetime
import math
from dataclasses import dataclass

from taubenturret import config


@dataclass(frozen=True)
class DaylightStatus:
    """Result of a daylight schedule check."""

    is_active: bool
    reason: str
    solar_elevation_deg: float | None = None


def solar_elevation_deg(utc_dt: datetime.datetime, lat: float, lon: float) -> float:
    """
    Compute approximate solar elevation angle (degrees above horizon) for a UTC timestamp.

    Uses standard NOAA solar position equations (accurate to ~0.5 deg, plenty for
    sunrise/sunset scheduling without external dependencies).
    """
    if utc_dt.tzinfo is None:
        utc_dt = utc_dt.replace(tzinfo=datetime.timezone.utc)
    else:
        utc_dt = utc_dt.astimezone(datetime.timezone.utc)

    day_of_year = utc_dt.timetuple().tm_yday
    hour_utc = utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0

    # Fractional year in radians
    gamma = 2.0 * math.pi / 365.0 * (day_of_year - 1 + (hour_utc - 12.0) / 24.0)

    # Equation of time (minutes)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )

    # Solar declination angle (radians)
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )

    # True solar time (minutes)
    time_offset = eqtime + 4.0 * lon
    tst = (hour_utc * 60.0 + time_offset) % 1440.0

    # Solar hour angle (degrees)
    ha_deg = tst / 4.0 - 180.0
    ha_rad = math.radians(ha_deg)
    lat_rad = math.radians(lat)

    sin_elev = math.sin(lat_rad) * math.sin(decl) + math.cos(lat_rad) * math.cos(decl) * math.cos(ha_rad)
    sin_elev = max(-1.0, min(1.0, sin_elev))
    return math.degrees(math.asin(sin_elev))


def _parse_hhmm(hhmm: str) -> datetime.time:
    parts = hhmm.strip().split(":")
    return datetime.time(int(parts[0]), int(parts[1]))


class DaylightScheduler:
    """Determines whether the turret should be actively scanning or sleeping for the night."""

    def __init__(
        self,
        mode: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        margin_minutes: int | None = None,
        fixed_start: str | None = None,
        fixed_end: str | None = None,
    ) -> None:
        self.mode = (mode or config.DAYLIGHT_MODE).lower()
        self.lat = config.LOCATION_LAT if lat is None else lat
        self.lon = config.LOCATION_LON if lon is None else lon
        self.margin_minutes = config.DAYLIGHT_MARGIN_MINUTES if margin_minutes is None else margin_minutes
        self.fixed_start = fixed_start or config.DAYLIGHT_FIXED_START
        self.fixed_end = fixed_end or config.DAYLIGHT_FIXED_END

    def check(self, now: datetime.datetime | None = None) -> DaylightStatus:
        """Evaluate whether the system should currently be active."""
        if self.mode == "always":
            return DaylightStatus(is_active=True, reason="DAYLIGHT_MODE=always")

        if now is None:
            now = datetime.datetime.now().astimezone()

        if self.mode == "fixed":
            t_start = _parse_hhmm(self.fixed_start)
            t_end = _parse_hhmm(self.fixed_end)
            current_t = now.time()
            active = t_start <= current_t <= t_end
            reason = (
                f"within fixed window {self.fixed_start}-{self.fixed_end}"
                if active
                else f"outside fixed window {self.fixed_start}-{self.fixed_end}"
            )
            return DaylightStatus(is_active=active, reason=reason)

        # Default: solar mode. Sun moves ~0.25 deg/min at mid-latitudes;
        # standard sunrise/sunset is -0.833 deg, shifted earlier/later by margin_minutes.
        # At ~51°N, 20 min corresponds to roughly -3.5° to -4.5° civil twilight.
        utc_now = now.astimezone(datetime.timezone.utc) if now.tzinfo else now.replace(tzinfo=datetime.timezone.utc)
        elev = solar_elevation_deg(utc_now, self.lat, self.lon)
        # Approximate altitude change rate near horizon at latitude phi: ~0.25 * cos(lat) deg/min
        deg_per_min = max(0.08, 0.25 * math.cos(math.radians(abs(self.lat))))
        threshold_deg = -0.833 - (self.margin_minutes * deg_per_min)
        active = elev >= threshold_deg
        reason = f"solar elevation {elev:.1f}° ({'>=' if active else '<'} {threshold_deg:.1f}°)"
        return DaylightStatus(is_active=active, reason=reason, solar_elevation_deg=elev)
