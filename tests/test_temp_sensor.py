from pathlib import Path

from taubenturret.hardware.temp_sensor import FrostGuard, parse_w1_slave


def test_parse_w1_slave_valid_and_invalid() -> None:
    good = "a3 01 4b 46 7f ff 0c 10 1c : crc=1c YES\na3 01 4b 46 7f ff 0c 10 1c t=14250\n"
    assert parse_w1_slave(good) == 14.25

    freezing = "ff ff 4b 46 7f ff 0c 10 1c : crc=1c YES\nff ff 4b 46 7f ff 0c 10 1c t=-1500\n"
    assert parse_w1_slave(freezing) == -1.5

    bad_crc = "a3 01 4b 46 7f ff 0c 10 1c : crc=1c NO\na3 01 4b 46 7f ff 0c 10 1c t=14250\n"
    assert parse_w1_slave(bad_crc) is None

    reset_glitch = "50 05 4b 46 7f ff 0c 10 1c : crc=1c YES\n50 05 4b 46 7f ff 0c 10 1c t=85000\n"
    assert parse_w1_slave(reset_glitch) is None


def test_frost_guard_triggers_below_threshold(tmp_path: Path) -> None:
    dev_dir = tmp_path / "28-00000abcdef"
    dev_dir.mkdir()
    slave = dev_dir / "w1_slave"

    slave.write_text("00 : crc=00 YES\n00 t=1500\n", encoding="utf-8")
    guard = FrostGuard(enabled=True, frost_temp_c=2.0, w1_base_dir=tmp_path, start_polling=False)
    assert guard.temperature_c == 1.5
    assert guard.is_frost is True

    slave.write_text("00 : crc=00 YES\n00 t=5500\n", encoding="utf-8")
    guard.poll_once()
    assert guard.temperature_c == 5.5
    assert guard.is_frost is False


def test_frost_guard_missing_sensor_fail_safe(tmp_path: Path) -> None:
    guard_safe = FrostGuard(enabled=True, fail_safe=True, w1_base_dir=tmp_path, start_polling=False)
    assert guard_safe.is_frost is True

    guard_open = FrostGuard(enabled=True, fail_safe=False, w1_base_dir=tmp_path, start_polling=False)
    assert guard_open.is_frost is False
