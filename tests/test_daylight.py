import datetime

from taubenturret.utils.daylight import DaylightScheduler, solar_elevation_deg


def test_solar_elevation_germany_summer_vs_night() -> None:
    # Central Germany (51.17°N, 10.45°E) on June 21
    noon_utc = datetime.datetime(2026, 6, 21, 11, 30, tzinfo=datetime.timezone.utc)
    midnight_utc = datetime.datetime(2026, 6, 21, 23, 30, tzinfo=datetime.timezone.utc)

    assert solar_elevation_deg(noon_utc, 51.1657, 10.4515) > 55.0
    assert solar_elevation_deg(midnight_utc, 51.1657, 10.4515) < -10.0


def test_daylight_scheduler_solar_and_fixed() -> None:
    solar = DaylightScheduler(mode="solar", lat=51.1657, lon=10.4515, margin_minutes=20)
    winter_noon = datetime.datetime(2026, 12, 21, 11, 30, tzinfo=datetime.timezone.utc)
    winter_evening = datetime.datetime(2026, 12, 21, 18, 0, tzinfo=datetime.timezone.utc)
    assert solar.check(winter_noon).is_active is True
    assert solar.check(winter_evening).is_active is False

    fixed = DaylightScheduler(mode="fixed", fixed_start="06:00", fixed_end="20:00")
    assert fixed.check(datetime.datetime(2026, 6, 1, 12, 0)).is_active is True
    assert fixed.check(datetime.datetime(2026, 6, 1, 22, 0)).is_active is False

    always = DaylightScheduler(mode="always")
    assert always.check(winter_evening).is_active is True
