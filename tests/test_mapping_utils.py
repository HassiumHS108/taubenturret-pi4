import math

from taubenturret.vision.mapping_utils import coords_to_angle


def test_center_pixel_maps_to_zero_angles() -> None:
    res = (1280, 960)
    phi, theta = coords_to_angle((res[0] - 1) / 2, (res[1] - 1) / 2, res, cam_tilt_deg=0.0)
    assert math.isclose(phi, 0.0, abs_tol=1e-6)
    assert math.isclose(theta, 0.0, abs_tol=1e-6)


def test_ov5647_horizontal_and_vertical_fov() -> None:
    # OV5647 specs: 2592x1944, f=3.6mm, pixel=1.4um -> ~53.5 deg HFOV, ~41.4 deg VFOV
    res = (1280, 960)
    phi_left, _ = coords_to_angle(0, 480, res, focal_length_mm=3.6, pixel_size_um=1.4, full_res_x=2592, cam_tilt_deg=0.0)
    phi_right, _ = coords_to_angle(1279, 480, res, focal_length_mm=3.6, pixel_size_um=1.4, full_res_x=2592, cam_tilt_deg=0.0)
    hfov = phi_right - phi_left
    assert 52.5 < hfov < 54.5

    _, theta_top = coords_to_angle(640, 0, res, focal_length_mm=3.6, pixel_size_um=1.4, full_res_x=2592, cam_tilt_deg=0.0)
    _, theta_bot = coords_to_angle(640, 959, res, focal_length_mm=3.6, pixel_size_um=1.4, full_res_x=2592, cam_tilt_deg=0.0)
    vfov = theta_top - theta_bot
    assert 40.5 < vfov < 42.5


def test_dynamic_scale_consistent_across_resolutions() -> None:
    phi_hi, theta_hi = coords_to_angle(960, 240, (1280, 960), cam_tilt_deg=5.0)
    phi_lo, theta_lo = coords_to_angle(480, 120, (640, 480), cam_tilt_deg=5.0)
    assert math.isclose(phi_hi, phi_lo, abs_tol=0.1)
    assert math.isclose(theta_hi, theta_lo, abs_tol=0.1)
