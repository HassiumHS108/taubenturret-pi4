# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Raspberry Pi camera capture with OV5647 support, hardware flip, and night pause/resume."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from threading import Event, Thread
from typing import Any

import numpy as np

from taubenturret import config

try:
    from libcamera import Transform
    from picamera2 import Picamera2, controls
except ImportError:
    Transform = None
    Picamera2 = None
    controls = None

logger = logging.getLogger(__name__)
logging.getLogger("picamera2").setLevel(logging.WARNING)


class CameraController:
    """Manages Picamera2 dual YUV420 streams with clean pause/resume for night sleep."""

    def __init__(self) -> None:
        if Picamera2 is None:
            msg = "picamera2 is not installed. On Raspberry Pi OS run: sudo apt install python3-picamera2"
            raise RuntimeError(msg)

        self.frame_delay = 1.0 / config.MOTION_DETECTION_RATE
        self.picam2: Any = None
        self.last_process_time = 0.0
        self.failed_captures = 0
        self.exit = False
        self._active_event = Event()
        self._active_event.set()
        self.frame_callbacks: list[Callable[[np.ndarray, np.ndarray], None]] = []

        self._initialize_camera()

        self.thread = Thread(target=self._run_loop, name="camera-capture", daemon=True)
        self.thread.start()

    def _initialize_camera(self) -> None:
        if self.picam2 is not None:
            try:
                self.picam2.stop()
                self.picam2.close()
            except Exception:
                logger.debug("Ignored error closing previous Picamera2 instance.", exc_info=True)
            self.picam2 = None

        try:
            self.picam2 = Picamera2()
        except IndexError as e:
            msg = (
                "No CSI camera detected. Check ribbon cable orientation and ensure "
                "`dtoverlay=ov5647` is enabled in /boot/firmware/config.txt for OV5647 clones."
            )
            raise RuntimeError(msg) from e

        transform = Transform(hflip=int(config.CAM_HFLIP), vflip=int(config.CAM_VFLIP)) if Transform else None
        picam_config = self.picam2.create_video_configuration(
            main={"size": config.CAM_RES, "format": "YUV420"},
            lores={"size": config.CAM_STREAM_RES, "format": "YUV420"},
            transform=transform,
            controls={"FrameRate": config.CAM_FPS, "ExposureValue": 0.3},
        )
        self.picam2.configure(picam_config)
        self.picam2.start()

        try:
            if controls is not None:
                self.picam2.set_controls({"AfMode": controls.AfModeEnum.Continuous})
        except Exception:
            logger.debug("Continuous autofocus not supported by camera sensor (expected for OV5647 fixed-focus).")

    def add_frame_callback(self, callback: Callable[[np.ndarray, np.ndarray], None]) -> None:
        self.frame_callbacks.append(callback)

    def pause(self) -> None:
        """Stop capturing frames during night sleep to keep Pi 4 cool and idle."""
        if not self._active_event.is_set():
            return
        self._active_event.clear()
        if self.picam2 is not None:
            try:
                self.picam2.stop()
            except Exception:
                logger.debug("Ignored error pausing camera.", exc_info=True)
        logger.info("Camera paused for night sleep.")

    def resume(self) -> None:
        """Resume camera capture at dawn."""
        if self._active_event.is_set():
            return
        if self.picam2 is not None:
            try:
                self.picam2.start()
            except Exception:
                logger.warning("Restarting camera hardware stack after sleep...")
                self._initialize_camera()
        else:
            self._initialize_camera()
        self._active_event.set()
        logger.info("Camera resumed for daylight operation.")

    def _run_loop(self) -> None:
        logger.info("Starting CameraController capture loop.")
        while not self.exit:
            if not self._active_event.wait(timeout=1.0):
                continue
            try:
                self._capture_once()
            except Exception:
                if not self._active_event.is_set() or self.exit:
                    continue
                logger.exception("Error in camera capture loop. Attempting recovery.")
                time.sleep(1.0)
                try:
                    self._initialize_camera()
                except Exception:
                    logger.exception("Camera recovery failed. Retrying in 5s...")
                    time.sleep(4.0)

    def _capture_once(self) -> None:
        req = self.picam2.capture_request()
        if not req:
            self.failed_captures += 1
            if self.failed_captures > 5:
                self.failed_captures = 0
                msg = "Camera stream stalled."
                raise RuntimeError(msg)
            time.sleep(0.1)
            return

        self.failed_captures = 0
        now = time.time()
        if now - self.last_process_time < self.frame_delay:
            req.release()
            return
        self.last_process_time = now

        try:
            main_yuv = req.make_array("main")
            lores_yuv = req.make_array("lores")
            for cb in self.frame_callbacks:
                try:
                    cb(main_yuv, lores_yuv)
                except Exception:
                    logger.exception("Error in camera frame callback.")
        finally:
            req.release()

    def close(self) -> None:
        self.exit = True
        self._active_event.set()
        if self.picam2 is not None:
            try:
                self.picam2.stop()
                self.picam2.close()
            except Exception:
                logger.debug("Ignored error closing camera.", exc_info=True)
            self.picam2 = None
        self.thread.join(timeout=2.0)
