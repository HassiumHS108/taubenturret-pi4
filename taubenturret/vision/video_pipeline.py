# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Coordinates camera capture, motion gating, and shot-only H.264 pre-roll recording (no livestream)."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from typing import Any

import cv2
import numpy as np

from taubenturret import config
from taubenturret.vision.camera_controller import CameraController
from taubenturret.vision.motion_detector import MotionDetector
from taubenturret.vision.recorder import ShotRecorder

logger = logging.getLogger(__name__)


class VideoPipeline:
    """Headless vision pipeline: converts high-res YUV to BGR ONLY while motion is active."""

    def __init__(
        self,
        camera_controller: CameraController,
        on_clip_saved: Callable[[Path, dict[str, Any]], None] | None = None,
        enable_recorder: bool = True,
    ) -> None:
        self.camera = camera_controller
        self.motion_detector = MotionDetector()
        self.recorder = ShotRecorder(on_clip_saved=on_clip_saved) if enable_recorder else None

        self.lock = Lock()
        self._latest_hires_bgr: np.ndarray | None = None
        self._latest_hires_region: dict[str, Any] | None = None
        self._latest_lores_bgr: np.ndarray | None = None
        self.is_active = False
        self._capture_preview = False

        self.t_last_motion: float = 0.0
        self.motion_off_delay = config.CAM_MOTION_OFF_DELAY

        if self.recorder is not None:
            self.recorder.start_buffer(self.camera.picam2)

        self.camera.add_frame_callback(self.process_frame)

    def enable_preview_frames(self, enabled: bool) -> None:
        """Enable low-res BGR snapshots (ONLY used during `--calibrate` mode)."""
        with self.lock:
            self._capture_preview = enabled

    def process_frame(self, main_yuv: np.ndarray, lores_yuv: np.ndarray) -> None:
        sres_x, sres_y = config.CAM_STREAM_RES
        lores_gray = lores_yuv[:sres_y, :sres_x]

        lores_bbox = self.motion_detector.detect(lores_gray)
        now = time.time()

        hires_bbox = None
        if lores_bbox is not None:
            self.t_last_motion = now
            scale_x = config.CAM_RES[0] / config.CAM_STREAM_RES[0]
            scale_y = config.CAM_RES[1] / config.CAM_STREAM_RES[1]
            hires_bbox = {
                "x1": int(lores_bbox["x1"] * scale_x),
                "y1": int(lores_bbox["y1"] * scale_y),
                "x2": int(lores_bbox["x2"] * scale_x),
                "y2": int(lores_bbox["y2"] * scale_y),
                "count": lores_bbox["count"],
            }

        is_active = now < (self.t_last_motion + self.motion_off_delay)
        hires_bgr = cv2.cvtColor(main_yuv, cv2.COLOR_YUV2BGR_I420) if is_active else None
        lores_bgr = cv2.cvtColor(lores_yuv, cv2.COLOR_YUV2BGR_I420) if self._capture_preview else None

        with self.lock:
            self._latest_hires_bgr = hires_bgr
            self._latest_hires_region = hires_bbox if is_active else None
            self.is_active = is_active
            if lores_bgr is not None:
                self._latest_lores_bgr = lores_bgr

    def get_current_state(self) -> tuple[np.ndarray | None, dict[str, Any] | None]:
        with self.lock:
            return self._latest_hires_bgr, self._latest_hires_region

    def get_preview_jpeg(self) -> bytes | None:
        """Encode latest low-res BGR frame to JPEG (used exclusively by `--calibrate`)."""
        with self.lock:
            frame = self._latest_lores_bgr.copy() if self._latest_lores_bgr is not None else None
        if frame is None:
            return None
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
        return buf.tobytes() if ok else None

    def has_motion(self) -> bool:
        with self.lock:
            return self.is_active

    def trigger_shot_clip(self, meta: dict[str, Any] | None = None) -> Path | None:
        if self.recorder is None:
            return None
        return self.recorder.trigger_shot_clip(meta=meta)

    def sleep(self) -> None:
        """Pause H.264 encoder and camera for silent night standby."""
        if self.recorder is not None:
            self.recorder.stop_buffer(self.camera.picam2)
        self.camera.pause()
        with self.lock:
            self.is_active = False
            self._latest_hires_bgr = None
            self._latest_hires_region = None

    def wake(self) -> None:
        """Resume camera, motion background model, and H.264 circular buffer at dawn."""
        self.motion_detector.reset()
        self.camera.resume()
        if self.recorder is not None:
            self.recorder.start_buffer(self.camera.picam2)

    def close(self) -> None:
        if self.recorder is not None:
            self.recorder.close(self.camera.picam2)
