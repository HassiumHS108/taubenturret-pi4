# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""In-process Ultralytics NCNN detector with person safety interlock and polygon zone filtering."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from taubenturret import config
from taubenturret.utils.zone_mask import TargetZoneMask

logger = logging.getLogger(__name__)

# Standard COCO class IDs used by YOLO11 / YOLO26
COCO_PERSON_CLASS_ID = 0
COCO_BIRD_CLASS_ID = 14


@dataclass(frozen=True)
class Target:
    """A confirmed bird target inside the allowed balcony zone."""

    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float
    label: str = "bird"

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        return (self.x1, self.y1, self.x2, self.y2)

    @property
    def center(self) -> tuple[float, float]:
        return (round((self.x1 + self.x2) / 2), round((self.y1 + self.y2) / 2))


@dataclass(frozen=True)
class DetectionOutcome:
    """Full result from a single inference pass, including safety interlock status."""

    target: Target | None
    person_detected: bool
    bird_outside_zone: bool
    inference_ms: float


class LocalTargetDetector:
    """
    Runs Ultralytics YOLO NCNN directly on the Raspberry Pi 4 CPU (no external backend).

    Safety pipeline:
      1. Crops around the motion bounding box (640x480) for small-bird detail and speed.
      2. Detects both `bird` (14) and `person` (0).
      3. Blocks immediately if any `person` is visible.
      4. Filters birds to those whose center falls inside the configured balcony `zone.json`.
      5. When a bird is found inside a cropped patch, runs an optional full-frame person
         verification pass so even a motionless person sitting elsewhere on the balcony
         suppresses firing.
    """

    def __init__(
        self,
        model_path: str | Path | None = None,
        zone_mask: TargetZoneMask | None = None,
        model_override: Any | None = None,
        imgsz: int | None = None,
        bird_conf: float | None = None,
        person_conf: float | None = None,
        person_interlock: bool | None = None,
        full_frame_person_check: bool | None = None,
    ) -> None:
        self.zone_mask = zone_mask if zone_mask is not None else TargetZoneMask()
        self.imgsz = config.AI_IMGSZ if imgsz is None else imgsz
        self.bird_conf = config.AI_CONFIDENCE if bird_conf is None else bird_conf
        self.person_conf = config.AI_PERSON_CONFIDENCE if person_conf is None else person_conf
        self.person_interlock = config.SAFETY_PERSON_INTERLOCK if person_interlock is None else person_interlock
        self.full_frame_person_check = (
            config.SAFETY_FULL_FRAME_PERSON_CHECK if full_frame_person_check is None else full_frame_person_check
        )

        if model_override is not None:
            self.model = model_override
        else:
            self.model = self._load_ultralytics_model(Path(model_path or config.AI_MODEL_PATH))

    @staticmethod
    def _load_ultralytics_model(model_path: Path) -> Any:
        from ultralytics import YOLO

        if not model_path.exists():
            # Automatic fallback if user exported yolo11n instead of yolo26n
            fallback = Path("models/yolo11n_ncnn_model")
            if fallback.exists():
                logger.warning(f"Model '{model_path}' not found; falling back to '{fallback}'.")
                model_path = fallback
            else:
                msg = (
                    f"NCNN model not found at '{model_path}'. "
                    "Run `make export-model` first to export YOLO to NCNN format."
                )
                raise FileNotFoundError(msg)

        logger.info(f"Loading local YOLO NCNN model from '{model_path}'...")
        return YOLO(str(model_path), task="detect")

    def _prepare_crop(
        self, frame: np.ndarray, motion_region: dict[str, int] | None
    ) -> tuple[np.ndarray, int, int, bool]:
        """Crop a 640x480 window around the motion region when motion fits inside it."""
        img = frame
        x_offset = 0
        y_offset = 0
        was_cropped = False

        if (
            motion_region
            and (motion_region["x2"] - motion_region["x1"]) * config.DETECTOR_CROP_PADDING_FACTOR
            <= config.DETECTOR_CROP_WIDTH
            and (motion_region["y2"] - motion_region["y1"]) * config.DETECTOR_CROP_PADDING_FACTOR
            <= config.DETECTOR_CROP_HEIGHT
        ):
            img_h, img_w = frame.shape[:2]
            if img_w > config.DETECTOR_CROP_WIDTH and img_h > config.DETECTOR_CROP_HEIGHT:
                cx = round((motion_region["x1"] + motion_region["x2"]) // 2)
                cy = round((motion_region["y1"] + motion_region["y2"]) // 2)

                left = max(0, cx - config.DETECTOR_CROP_WIDTH // 2)
                right = min(img_w, cx + config.DETECTOR_CROP_WIDTH // 2)
                if left == 0:
                    right = config.DETECTOR_CROP_WIDTH
                if right == img_w:
                    left = img_w - config.DETECTOR_CROP_WIDTH

                top = max(0, cy - config.DETECTOR_CROP_HEIGHT // 2)
                bottom = min(img_h, cy + config.DETECTOR_CROP_HEIGHT // 2)
                if top == 0:
                    bottom = config.DETECTOR_CROP_HEIGHT
                if bottom == img_h:
                    top = img_h - config.DETECTOR_CROP_HEIGHT

                img = frame[top:bottom, left:right]
                x_offset = left
                y_offset = top
                was_cropped = True

        return img, x_offset, y_offset, was_cropped

    def _run_model(self, img: np.ndarray, classes: list[int], min_conf: float) -> list[dict[str, Any]]:
        results = self.model(
            img,
            imgsz=self.imgsz,
            conf=min_conf,
            classes=classes,
            verbose=False,
        )
        if not results:
            return []
        return list(results[0].summary())

    def detect(
        self,
        motion_region: dict[str, int] | None = None,
        frame: np.ndarray | None = None,
    ) -> DetectionOutcome:
        """Analyze the BGR frame and return a safe, zone-filtered bird target if present."""
        if frame is None:
            return DetectionOutcome(target=None, person_detected=False, bird_outside_zone=False, inference_ms=0.0)

        t0 = time.perf_counter()
        img_h, img_w = frame.shape[:2]
        frame_res = (img_w, img_h)

        crop, x_offset, y_offset, was_cropped = self._prepare_crop(frame, motion_region)

        classes = [COCO_BIRD_CLASS_ID]
        min_conf = self.bird_conf
        if self.person_interlock:
            classes = [COCO_PERSON_CLASS_ID, COCO_BIRD_CLASS_ID]
            min_conf = min(self.bird_conf, self.person_conf)

        raw_detections = self._run_model(crop, classes=classes, min_conf=min_conf)

        # Step 1: Immediate person interlock check in the analyzed region
        if self.person_interlock:
            for det in raw_detections:
                if det.get("class") == COCO_PERSON_CLASS_ID or det.get("name") == "person":
                    if float(det.get("confidence", 0.0)) >= self.person_conf:
                        elapsed_ms = (time.perf_counter() - t0) * 1000.0
                        logger.info("Safety interlock: person detected in frame — firing suppressed.")
                        return DetectionOutcome(
                            target=None,
                            person_detected=True,
                            bird_outside_zone=False,
                            inference_ms=elapsed_ms,
                        )

        # Step 2: Filter bird candidates by confidence and target-zone polygon
        bird_candidates: list[Target] = []
        saw_bird_outside_zone = False
        for det in raw_detections:
            is_bird = det.get("class") == COCO_BIRD_CLASS_ID or det.get("name") == "bird"
            conf = float(det.get("confidence", 0.0))
            if not is_bird or conf < self.bird_conf:
                continue

            box = det["box"]
            x1 = int(box["x1"] + x_offset)
            y1 = int(box["y1"] + y_offset)
            x2 = int(box["x2"] + x_offset)
            y2 = int(box["y2"] + y_offset)
            cand = Target(x1=x1, y1=y1, x2=x2, y2=y2, confidence=conf)

            cx, cy = cand.center
            if self.zone_mask.contains_pixel(cx, cy, frame_res):
                bird_candidates.append(cand)
            else:
                saw_bird_outside_zone = True

        if not bird_candidates:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return DetectionOutcome(
                target=None,
                person_detected=False,
                bird_outside_zone=saw_bird_outside_zone,
                inference_ms=elapsed_ms,
            )

        # Step 3: If we ran on a cropped patch, double-check the FULL frame for any stationary person
        if self.person_interlock and self.full_frame_person_check and was_cropped:
            person_dets = self._run_model(frame, classes=[COCO_PERSON_CLASS_ID], min_conf=self.person_conf)
            for det in person_dets:
                if float(det.get("confidence", 0.0)) >= self.person_conf:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    logger.info("Safety interlock (full-frame check): stationary person visible — firing suppressed.")
                    return DetectionOutcome(
                        target=None,
                        person_detected=True,
                        bird_outside_zone=False,
                        inference_ms=elapsed_ms,
                    )

        # Pick highest-confidence bird inside the target zone
        best_target = max(bird_candidates, key=lambda t: t.confidence)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        logger.info(
            f"Bird confirmed ({best_target.confidence * 100:.0f}%) at center={best_target.center} "
            f"in {elapsed_ms:.0f} ms."
        )
        return DetectionOutcome(
            target=best_target,
            person_detected=False,
            bird_outside_zone=False,
            inference_ms=elapsed_ms,
        )
