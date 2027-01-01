from typing import Any

import numpy as np

from taubenturret.utils.zone_mask import TargetZoneMask
from taubenturret.vision.local_detector import COCO_BIRD_CLASS_ID, COCO_PERSON_CLASS_ID, LocalTargetDetector


class _FakeResult:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self._items = items

    def summary(self) -> list[dict[str, Any]]:
        return self._items


class _FakeYOLO:
    """Returns scripted detections depending on whether full frame or cropped patch is passed."""

    def __init__(
        self,
        crop_dets: list[dict[str, Any]],
        full_dets: list[dict[str, Any]] | None = None,
    ) -> None:
        self.crop_dets = crop_dets
        self.full_dets = full_dets if full_dets is not None else []
        self.calls: list[tuple[tuple[int, ...], list[int]]] = []

    def __call__(self, img: np.ndarray, *, imgsz: int, conf: float, classes: list[int], verbose: bool) -> list[_FakeResult]:
        self.calls.append((img.shape, list(classes)))
        # Distinguish full-frame person re-check vs initial pass
        if classes == [COCO_PERSON_CLASS_ID]:
            return [_FakeResult(self.full_dets)]
        return [_FakeResult(self.crop_dets)]


def test_bird_inside_zone_returns_absolute_target() -> None:
    frame = np.zeros((960, 1280, 3), dtype=np.uint8)
    motion = {"x1": 600, "y1": 400, "x2": 700, "y2": 500}
    fake_model = _FakeYOLO(
        crop_dets=[
            {
                "name": "bird",
                "class": COCO_BIRD_CLASS_ID,
                "confidence": 0.82,
                "box": {"x1": 300, "y1": 200, "x2": 360, "y2": 260},
            }
        ]
    )
    zone = TargetZoneMask(points=[(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)])
    detector = LocalTargetDetector(zone_mask=zone, model_override=fake_model)

    outcome = detector.detect(motion, frame=frame)
    assert outcome.person_detected is False
    assert outcome.target is not None
    assert outcome.target.confidence == 0.82
    # Motion center=(650,450) -> crop left=330, top=210 -> abs center=(660, 440)
    assert outcome.target.center == (660, 440)


def test_bird_outside_zone_is_ignored() -> None:
    frame = np.zeros((960, 1280, 3), dtype=np.uint8)
    motion = {"x1": 10, "y1": 10, "x2": 80, "y2": 80}
    fake_model = _FakeYOLO(
        crop_dets=[
            {
                "name": "bird",
                "class": COCO_BIRD_CLASS_ID,
                "confidence": 0.90,
                "box": {"x1": 20, "y1": 20, "x2": 60, "y2": 60},
            }
        ]
    )
    zone = TargetZoneMask(points=[(0.4, 0.4), (0.9, 0.4), (0.9, 0.9), (0.4, 0.9)])
    detector = LocalTargetDetector(zone_mask=zone, model_override=fake_model)

    outcome = detector.detect(motion, frame=frame)
    assert outcome.target is None
    assert outcome.bird_outside_zone is True


def test_person_in_crop_blocks_firing() -> None:
    frame = np.zeros((960, 1280, 3), dtype=np.uint8)
    fake_model = _FakeYOLO(
        crop_dets=[
            {"name": "bird", "class": COCO_BIRD_CLASS_ID, "confidence": 0.91, "box": {"x1": 100, "y1": 100, "x2": 150, "y2": 150}},
            {"name": "person", "class": COCO_PERSON_CLASS_ID, "confidence": 0.65, "box": {"x1": 200, "y1": 50, "x2": 400, "y2": 450}},
        ]
    )
    detector = LocalTargetDetector(zone_mask=TargetZoneMask(points=[]), model_override=fake_model)
    outcome = detector.detect(None, frame=frame)
    assert outcome.person_detected is True
    assert outcome.target is None


def test_stationary_person_outside_crop_caught_by_full_frame_check() -> None:
    frame = np.zeros((960, 1280, 3), dtype=np.uint8)
    motion = {"x1": 600, "y1": 400, "x2": 700, "y2": 500}
    fake_model = _FakeYOLO(
        crop_dets=[
            {"name": "bird", "class": COCO_BIRD_CLASS_ID, "confidence": 0.85, "box": {"x1": 300, "y1": 200, "x2": 360, "y2": 260}}
        ],
        full_dets=[
            {"name": "person", "class": COCO_PERSON_CLASS_ID, "confidence": 0.55, "box": {"x1": 20, "y1": 100, "x2": 220, "y2": 800}}
        ],
    )
    detector = LocalTargetDetector(zone_mask=TargetZoneMask(points=[]), model_override=fake_model)
    outcome = detector.detect(motion, frame=frame)
    assert outcome.person_detected is True
    assert outcome.target is None
    assert len(fake_model.calls) == 2
