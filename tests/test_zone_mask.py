from pathlib import Path

from taubenturret.utils.zone_mask import TargetZoneMask, point_in_polygon


def test_point_in_polygon_square() -> None:
    square = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]
    assert point_in_polygon(0.5, 0.5, square) is True
    assert point_in_polygon(0.1, 0.5, square) is False
    assert point_in_polygon(0.9, 0.9, square) is False


def test_zone_mask_save_load_roundtrip(tmp_path: Path) -> None:
    zone_file = tmp_path / "zone.json"
    mask = TargetZoneMask(path=zone_file)
    assert mask.is_configured is False
    assert mask.contains_pixel(10, 10, (1280, 960)) is True  # unconfigured -> full frame

    mask.save([(0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75)])
    reloaded = TargetZoneMask(path=zone_file)
    assert reloaded.is_configured is True
    assert reloaded.contains_pixel(640, 480, (1280, 960)) is True
    assert reloaded.contains_pixel(100, 100, (1280, 960)) is False
