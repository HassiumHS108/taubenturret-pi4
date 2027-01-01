# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Centralized environment-based configuration for TaubenTurret Pi 4."""

from __future__ import annotations

import logging
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _get_float(key: str, default: float) -> float:
    return float(os.environ.get(key, default))


def _get_int(key: str, default: int) -> int:
    return int(os.environ.get(key, default))


def _get_bool(key: str, default: bool) -> bool:
    val = os.environ.get(key)
    if val is None:
        return default
    return str(val).strip().lower() in ("true", "1", "yes", "y", "t")


def _get_str(key: str, default: str) -> str:
    return os.environ.get(key, default).strip()


def _get_log_level(key: str, default: int) -> int:
    val = os.environ.get(key)
    if not val:
        return default
    if val.isdigit():
        return int(val)
    return getattr(logging, val.strip().upper(), default)


def _get_res(key: str, default: str) -> tuple[int, int]:
    val = os.environ.get(key, default)
    try:
        parts = val.lower().split("x")
        return int(parts[0].strip()), int(parts[1].strip())
    except (ValueError, IndexError):
        parts = default.lower().split("x")
        return int(parts[0].strip()), int(parts[1].strip())


# --- Main Application ---
MOTION_DETECTION_RATE: float = _get_float("MOTION_DETECTION_RATE", 10.0)
TARGET_DETECTION_RATE: float = _get_float("TARGET_DETECTION_RATE", 2.5)
LOG_LEVEL: int = _get_log_level("LOG_LEVEL", logging.INFO)
LOG_FILE: str = _get_str("LOG_FILE", "taubenturret.log")

# --- On-Device AI (NCNN) ---
AI_MODEL_PATH: str = _get_str("AI_MODEL_PATH", "models/yolo26n_ncnn_model")
AI_IMGSZ: int = _get_int("AI_IMGSZ", 416)
AI_CONFIDENCE: float = _get_float("AI_CONFIDENCE", 0.35)
AI_PERSON_CONFIDENCE: float = _get_float("AI_PERSON_CONFIDENCE", 0.30)
SAFETY_PERSON_INTERLOCK: bool = _get_bool("SAFETY_PERSON_INTERLOCK", True)
SAFETY_FULL_FRAME_PERSON_CHECK: bool = _get_bool("SAFETY_FULL_FRAME_PERSON_CHECK", True)
TARGET_ZONE_FILE: Path = Path(_get_str("TARGET_ZONE_FILE", "zone.json"))

# --- Camera (Defaults calibrated for OV5647 Pi Camera clone) ---
CAM_FPS: int = _get_int("CAM_FPS", 10)
CAM_TILT: float = _get_float("CAM_TILT", 0.0)
CAM_FOCAL_LENGTH: float = _get_float("CAM_FOCAL_LENGTH", 3.6)
CAM_PIXEL_SIZE: float = _get_float("CAM_PIXEL_SIZE", 1.4)
CAM_FULL_RES_X: int = _get_int("CAM_FULL_RES_X", 2592)
CAM_FULL_RES_Y: int = _get_int("CAM_FULL_RES_Y", 1944)
CAM_RES: tuple[int, int] = _get_res("CAM_RES", "1280x960")
CAM_STREAM_RES: tuple[int, int] = _get_res("CAM_STREAM_RES", "640x480")
CAM_HFLIP: bool = _get_bool("CAM_HFLIP", False)
CAM_VFLIP: bool = _get_bool("CAM_VFLIP", False)

# --- Motion Detection & Cropping ---
CAM_MOTION_RES_FACTOR: float = _get_float("CAM_MOTION_RES_FACTOR", 0.5)
CAM_MOTION_MIN_AREA: float = _get_float("CAM_MOTION_MIN_AREA", 0.4)
CAM_MOTION_THRESHOLD: int = _get_int("CAM_MOTION_THRESHOLD", 15)
CAM_MOTION_BG_LEARNING_RATE: float = _get_float("CAM_MOTION_BG_LEARNING_RATE", 0.1)
CAM_MOTION_OFF_DELAY: float = _get_float("CAM_MOTION_OFF_DELAY", 5.0)
DETECTOR_CROP_PADDING_FACTOR: float = _get_float("DETECTOR_CROP_PADDING_FACTOR", 1.2)
DETECTOR_CROP_WIDTH: int = _get_int("DETECTOR_CROP_WIDTH", 640)
DETECTOR_CROP_HEIGHT: int = _get_int("DETECTOR_CROP_HEIGHT", 480)

# --- Daylight Schedule ---
DAYLIGHT_MODE: str = _get_str("DAYLIGHT_MODE", "solar").lower()
LOCATION_LAT: float = _get_float("LOCATION_LAT", 51.1657)
LOCATION_LON: float = _get_float("LOCATION_LON", 10.4515)
DAYLIGHT_MARGIN_MINUTES: int = _get_int("DAYLIGHT_MARGIN_MINUTES", 20)
DAYLIGHT_FIXED_START: str = _get_str("DAYLIGHT_FIXED_START", "05:30")
DAYLIGHT_FIXED_END: str = _get_str("DAYLIGHT_FIXED_END", "21:30")

# --- Turret & Servos ---
TURRET_DEACTIVATION_DELAY: float = _get_float("TURRET_DEACTIVATION_DELAY", 5.0)
TURRET_PARK_PAN: float = _get_float("TURRET_PARK_PAN", 0.0)
TURRET_PARK_TILT: float = _get_float("TURRET_PARK_TILT", -10.0)
TURRET_PARK_DETACH: bool = _get_bool("TURRET_PARK_DETACH", True)
TURRET_MIN_PAN: float = _get_float("TURRET_MIN_PAN", -60.0)
TURRET_MAX_PAN: float = _get_float("TURRET_MAX_PAN", 60.0)
TURRET_MIN_TILT: float = _get_float("TURRET_MIN_TILT", -30.0)
TURRET_MAX_TILT: float = _get_float("TURRET_MAX_TILT", 35.0)

SERVO_PAN_PIN: int = _get_int("SERVO_PAN_PIN", 18)
SERVO_PAN_MIN_PULSEWIDTH: float = _get_float("SERVO_PAN_MIN_PULSEWIDTH", 0.0005)
SERVO_PAN_MAX_PULSEWIDTH: float = _get_float("SERVO_PAN_MAX_PULSEWIDTH", 0.0025)
SERVO_PAN_MIN_ANGLE: float = _get_float("SERVO_PAN_MIN_ANGLE", 90.0)
SERVO_PAN_MAX_ANGLE: float = _get_float("SERVO_PAN_MAX_ANGLE", -90.0)
SERVO_PAN_MIDPOINT: float = _get_float("SERVO_PAN_MIDPOINT", 0.0)
SERVO_PAN_SPEED: float = _get_float("SERVO_PAN_SPEED", 100.0)

SERVO_TILT_PIN: int = _get_int("SERVO_TILT_PIN", 19)
SERVO_TILT_MIN_PULSEWIDTH: float = _get_float("SERVO_TILT_MIN_PULSEWIDTH", 0.0005)
SERVO_TILT_MAX_PULSEWIDTH: float = _get_float("SERVO_TILT_MAX_PULSEWIDTH", 0.0025)
SERVO_TILT_MIN_ANGLE: float = _get_float("SERVO_TILT_MIN_ANGLE", -90.0)
SERVO_TILT_MAX_ANGLE: float = _get_float("SERVO_TILT_MAX_ANGLE", 90.0)
SERVO_TILT_MIDPOINT: float = _get_float("SERVO_TILT_MIDPOINT", 0.0)
SERVO_TILT_SPEED: float = _get_float("SERVO_TILT_SPEED", 50.0)

# --- Watergun Relay ---
GPIO_CHIP: str = _get_str("GPIO_CHIP", "")
WG_RELAY_GPIO_PIN: int = _get_int("WG_RELAY_GPIO_PIN", 2)
WG_RELAY_HIGH_ACTIVE: bool = _get_bool("WG_RELAY_HIGH_ACTIVE", True)
WG_FIRE_COOLDOWN: float = _get_float("WG_FIRE_COOLDOWN", 1.5)
WG_FIRE_DURATION: float = _get_float("WG_FIRE_DURATION", 0.30)

# --- Frost Guard & Piezo Buzzer ---
FROST_GUARD_ENABLED: bool = _get_bool("FROST_GUARD_ENABLED", True)
FROST_TEMP_C: float = _get_float("FROST_TEMP_C", 2.0)
TEMP_POLL_INTERVAL: float = _get_float("TEMP_POLL_INTERVAL", 60.0)
FROST_FAIL_SAFE: bool = _get_bool("FROST_FAIL_SAFE", False)
BUZZER_ENABLED: bool = _get_bool("BUZZER_ENABLED", True)
BUZZER_GPIO_PIN: int = _get_int("BUZZER_GPIO_PIN", 27)
BUZZER_HIGH_ACTIVE: bool = _get_bool("BUZZER_HIGH_ACTIVE", True)
BUZZER_PATTERN_PULSES: int = _get_int("BUZZER_PATTERN_PULSES", 3)
BUZZER_PULSE_ON_SEC: float = _get_float("BUZZER_PULSE_ON_SEC", 0.18)
BUZZER_PULSE_OFF_SEC: float = _get_float("BUZZER_PULSE_OFF_SEC", 0.10)

# --- Shot-Only Hardware H.264 Recording ---
RECORD_ON_SHOT: bool = _get_bool("RECORD_ON_SHOT", True)
RECORD_DIRECTORY: Path = Path(_get_str("RECORD_DIRECTORY", "recordings"))
RECORD_BITRATE: int = _get_int("RECORD_BITRATE", 2000000)
RECORD_PREROLL_SECONDS: int = _get_int("RECORD_PREROLL_SECONDS", 4)
RECORD_POSTROLL_SECONDS: int = _get_int("RECORD_POSTROLL_SECONDS", 5)
RECORD_MAX_FILES: int = _get_int("RECORD_MAX_FILES", 100)

# --- CallMeBot WhatsApp Alerts ---
CALLMEBOT_ENABLED: bool = _get_bool("CALLMEBOT_ENABLED", False)
CALLMEBOT_PHONE: str = _get_str("CALLMEBOT_PHONE", "")
CALLMEBOT_APIKEY: str = _get_str("CALLMEBOT_APIKEY", "")
CALLMEBOT_MIN_INTERVAL_SEC: float = _get_float("CALLMEBOT_MIN_INTERVAL_SEC", 30.0)
CALLMEBOT_FROST_ALERT_COOLDOWN_SEC: float = _get_float("CALLMEBOT_FROST_ALERT_COOLDOWN_SEC", 43200.0)

# --- Optional Lean Static Clip Server ---
CLIP_SERVER_ENABLED: bool = _get_bool("CLIP_SERVER_ENABLED", False)
CLIP_SERVER_HOST: str = _get_str("CLIP_SERVER_HOST", "0.0.0.0")
CLIP_SERVER_PORT: int = _get_int("CLIP_SERVER_PORT", 8082)
CLIP_SERVER_TOKEN: str = _get_str("CLIP_SERVER_TOKEN", "")
CLIP_BASE_URL: str = _get_str("CLIP_BASE_URL", "").rstrip("/")

# --- On-Demand Calibration Web Server ---
CALIBRATE_HOST: str = _get_str("CALIBRATE_HOST", "0.0.0.0")
CALIBRATE_PORT: int = _get_int("CALIBRATE_PORT", 8080)
