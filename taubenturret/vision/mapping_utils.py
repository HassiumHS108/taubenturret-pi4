# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Mathematical utilities for translating 2D image coordinates into 3D pan/tilt angles."""

from __future__ import annotations

import math

from taubenturret import config


def coords_to_angle(
    x: float,
    y: float,
    res: tuple[int, int],
    *,
    focal_length_mm: float | None = None,
    pixel_size_um: float | None = None,
    full_res_x: int | None = None,
    cam_tilt_deg: float | None = None,
) -> tuple[float, float]:
    """
    Convert 2D image pixel coordinates (x, y) to physical (pan_angle, tilt_angle) in degrees.

    Dynamically computes the sensor scale factor from `res[0] / full_res_x` so changing
    CAM_RES never drifts out of sync with the camera intrinsics (defaults tuned for OV5647).
    """
    focal = config.CAM_FOCAL_LENGTH if focal_length_mm is None else focal_length_mm
    px_um = config.CAM_PIXEL_SIZE if pixel_size_um is None else pixel_size_um
    sensor_w = config.CAM_FULL_RES_X if full_res_x is None else full_res_x
    tilt_offset = config.CAM_TILT if cam_tilt_deg is None else cam_tilt_deg

    scale_factor = res[0] / sensor_w
    f_px = (focal * 1000.0 / px_um) * scale_factor

    cx = (res[0] - 1) / 2.0
    cy = (res[1] - 1) / 2.0

    v_x = (x - cx) / f_px
    v_y = (y - cy) / f_px

    phi = math.degrees(math.atan(v_x))
    theta = -math.degrees(math.atan(v_y)) + tilt_offset
    return phi, theta
