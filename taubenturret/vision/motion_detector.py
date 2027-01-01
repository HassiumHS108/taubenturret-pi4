# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Lightweight float32 background subtraction on downscaled grayscale frames."""

from __future__ import annotations

import logging
import time
from typing import Any

import cv2
import numpy as np

from taubenturret import config

logger = logging.getLogger(__name__)


class MotionDetector:
    """Applies SIMD-friendly float32 background subtraction to gate on-device YOLO inference."""

    def __init__(self) -> None:
        stream_w, stream_h = config.CAM_STREAM_RES
        motion_w = stream_w * config.CAM_MOTION_RES_FACTOR
        motion_h = stream_h * config.CAM_MOTION_RES_FACTOR

        self.min_area = (config.CAM_MOTION_MIN_AREA / 100.0) * motion_w * motion_h
        self.threshold = config.CAM_MOTION_THRESHOLD
        self.blur_size = (5, 5)
        self.bg_learning_rate = config.CAM_MOTION_BG_LEARNING_RATE

        self.bg_model: np.ndarray | None = None
        self.warmup_delay = config.CAM_MOTION_OFF_DELAY
        self.start_time = time.time()

    def reset(self) -> None:
        """Reset background model (called when resuming from night sleep)."""
        self.bg_model = None
        self.start_time = time.time()

    def detect(self, frame_gray: np.ndarray) -> dict[str, Any] | None:
        """Return bounding box in CAM_STREAM_RES coordinates if significant motion is detected."""
        current_time = time.time()

        h, w = frame_gray.shape[:2]
        small_w = max(1, int(w * config.CAM_MOTION_RES_FACTOR))
        small_h = max(1, int(h * config.CAM_MOTION_RES_FACTOR))
        small_gray = cv2.resize(frame_gray, (small_w, small_h), interpolation=cv2.INTER_NEAREST)
        gray = cv2.blur(small_gray, self.blur_size)

        if self.bg_model is None:
            self.bg_model = gray.astype(np.float32)
            return None

        cv2.accumulateWeighted(gray, self.bg_model, self.bg_learning_rate)

        if current_time - self.start_time < self.warmup_delay:
            return None

        frame_diff = cv2.absdiff(gray, cv2.convertScaleAbs(self.bg_model))
        _, thresh = cv2.threshold(frame_diff, self.threshold, 255, cv2.THRESH_BINARY)
        thresh = cv2.dilate(thresh, None, iterations=2)

        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        valid_contours = []
        for c in contours:
            area = float(cv2.contourArea(c))
            if area > self.min_area:
                valid_contours.append((c, area))

        if valid_contours:
            best_contour, max_area = max(valid_contours, key=lambda item: item[1])
            bx, by, bw, bh = cv2.boundingRect(best_contour)

            scale_up = 1.0 / config.CAM_MOTION_RES_FACTOR
            return {
                "x1": int(bx * scale_up),
                "y1": int(by * scale_up),
                "x2": int((bx + bw) * scale_up),
                "y2": int((by + bh) * scale_up),
                "count": max_area * (scale_up**2),
            }

        return None
