#!/usr/bin/env python3
# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""Main CLI and headless daemon entrypoint for TaubenTurret Pi 4."""

from __future__ import annotations

import argparse
import contextlib
import logging
import sys
import time
from pathlib import Path
from typing import Any

from taubenturret import config
from taubenturret.hardware.temp_sensor import FrostGuard
from taubenturret.hardware.turret_controller import TurretController
from taubenturret.notify.callmebot import CallMeBotNotifier
from taubenturret.notify.clip_server import ClipFileServer
from taubenturret.utils.daylight import DaylightScheduler
from taubenturret.utils.system_health import check_system_health
from taubenturret.utils.zone_mask import TargetZoneMask
from taubenturret.vision.camera_controller import CameraController
from taubenturret.vision.local_detector import LocalTargetDetector
from taubenturret.vision.mapping_utils import coords_to_angle
from taubenturret.vision.video_pipeline import VideoPipeline

logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if config.LOG_FILE:
        handlers.append(logging.FileHandler(config.LOG_FILE))
    logging.basicConfig(
        level=config.LOG_LEVEL,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
        force=True,
    )


def _run_test_whatsapp() -> int:
    notifier = CallMeBotNotifier(enabled=True, start_worker=False)
    ok = notifier.send_text_sync("TaubenTurret Pi 4 test: CallMeBot WhatsApp alerts are working!")
    notifier.close()
    return 0 if ok else 1


def _run_calibrate() -> int:
    zone_mask = TargetZoneMask()
    frost_guard = FrostGuard()
    notifier = CallMeBotNotifier(start_worker=False)
    turret_controller: TurretController | None = None
    camera_controller: CameraController | None = None
    video_pipeline: VideoPipeline | None = None

    try:
        turret_controller = TurretController()
        camera_controller = CameraController()
        video_pipeline = VideoPipeline(camera_controller, enable_recorder=False)

        from taubenturret.calibrate.server import run_calibration_server

        run_calibration_server(video_pipeline, turret_controller, zone_mask, frost_guard, notifier)
    except KeyboardInterrupt:
        logger.info("Calibration stopped.")
    finally:
        with contextlib.suppress(Exception):
            if turret_controller:
                turret_controller.close()
        with contextlib.suppress(Exception):
            if video_pipeline:
                video_pipeline.close()
        with contextlib.suppress(Exception):
            if camera_controller:
                camera_controller.close()
        with contextlib.suppress(Exception):
            frost_guard.close()
        with contextlib.suppress(Exception):
            notifier.close()
    return 0


def _run_headless() -> int:  # noqa: C901
    check_system_health()

    zone_mask = TargetZoneMask()
    daylight = DaylightScheduler()
    frost_guard = FrostGuard()
    notifier = CallMeBotNotifier()
    clip_server: ClipFileServer | None = None
    turret_controller: TurretController | None = None
    camera_controller: CameraController | None = None
    video_pipeline: VideoPipeline | None = None

    def on_clip_saved(mp4_path: Path, meta: dict[str, Any]) -> None:
        notifier.notify_shot(
            mode=str(meta.get("mode", "water")),
            confidence=float(meta.get("confidence", 0.0)),
            temp_c=meta.get("temp_c"),
            clip_path=mp4_path,
        )

    try:
        if config.CLIP_SERVER_ENABLED:
            clip_server = ClipFileServer()
            clip_server.start()

        detector = LocalTargetDetector(zone_mask=zone_mask)
        turret_controller = TurretController()
        camera_controller = CameraController()
        video_pipeline = VideoPipeline(camera_controller, on_clip_saved=on_clip_saved, enable_recorder=True)

        logger.info("TaubenTurret Pi 4 started in headless mode (no livestream).")

        t_lastwarn = 0.0
        t_target: float | None = None
        sleeping_for_night = False

        while True:
            # --- 1. Daylight check (silent night sleep) ---
            dl = daylight.check()
            if not dl.is_active:
                if not sleeping_for_night:
                    logger.info(f"Entering night sleep ({dl.reason}).")
                    turret_controller.park(detach=True)
                    video_pipeline.sleep()
                    t_target = None
                    sleeping_for_night = True
                time.sleep(30.0)
                continue

            if sleeping_for_night:
                logger.info(f"Waking up for daylight ({dl.reason}).")
                video_pipeline.wake()
                sleeping_for_night = False

            # --- 2. Frost alert check ---
            is_frost = frost_guard.is_frost
            temp_c = frost_guard.temperature_c
            if is_frost and temp_c is not None:
                notifier.notify_frost(temp_c=temp_c, buzzer_active=turret_controller.buzzer.enabled)

            # --- 3. Motion-gated on-device AI & firing ---
            t_loopstart = time.time()
            try:
                if video_pipeline.has_motion():
                    frame, region = video_pipeline.get_current_state()
                    if frame is not None:
                        outcome = detector.detect(region, frame=frame)
                        if outcome.target is not None:
                            t_target = t_loopstart
                            phi, theta = coords_to_angle(*outcome.target.center, config.CAM_RES)
                            action_mode = turret_controller.fire_at(phi, theta, frost_mode=is_frost)

                            if action_mode in ("water", "buzzer"):
                                clip_meta = {
                                    "mode": action_mode,
                                    "confidence": outcome.target.confidence,
                                    "temp_c": temp_c,
                                }
                                clip_started = video_pipeline.trigger_shot_clip(meta=clip_meta)
                                if clip_started is None:
                                    # Recording disabled: send WhatsApp text immediately
                                    notifier.notify_shot(
                                        mode=action_mode,
                                        confidence=outcome.target.confidence,
                                        temp_c=temp_c,
                                        clip_path=None,
                                    )

                if t_target is not None and (t_loopstart - t_target) > config.TURRET_DEACTIVATION_DELAY:
                    logger.debug("Target lost. Parking turret...")
                    turret_controller.park(detach=config.TURRET_PARK_DETACH)
                    t_target = None
            except Exception:
                logger.exception("Unexpected error in main detection loop.")

            # --- 4. Pace loop to TARGET_DETECTION_RATE ---
            t_loopend = time.time()
            loop_duration = t_loopend - t_loopstart
            target_budget = 1.0 / config.TARGET_DETECTION_RATE
            delta_t = target_budget - loop_duration
            if delta_t < -(target_budget * 0.35) and (t_loopend - t_lastwarn) > 60.0:
                logger.warning(
                    f"On-device detection took {loop_duration * 1000:.0f} ms (budget {target_budget * 1000:.0f} ms). "
                    "Consider lowering TARGET_DETECTION_RATE or setting AI_IMGSZ=320."
                )
                t_lastwarn = t_loopend
            if delta_t > 0:
                time.sleep(delta_t)
    except KeyboardInterrupt:
        logger.info("Shutting down TaubenTurret Pi 4...")
    finally:
        with contextlib.suppress(Exception):
            if clip_server:
                clip_server.close()
        with contextlib.suppress(Exception):
            if turret_controller:
                turret_controller.close()
        with contextlib.suppress(Exception):
            if video_pipeline:
                video_pipeline.close()
        with contextlib.suppress(Exception):
            if camera_controller:
                camera_controller.close()
        with contextlib.suppress(Exception):
            frost_guard.close()
        with contextlib.suppress(Exception):
            notifier.close()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="taubenturret",
        description="Standalone Raspberry Pi 4 automated pigeon deterrent (no external AI server).",
    )
    parser.add_argument(
        "--calibrate",
        action="store_true",
        help="Start temporary local web UI to draw balcony target-zone polygon and test servos/relay/buzzer.",
    )
    parser.add_argument(
        "--test-whatsapp",
        action="store_true",
        help="Send a single CallMeBot WhatsApp test message and exit.",
    )
    args = parser.parse_args()

    _configure_logging()

    if args.test_whatsapp:
        sys.exit(_run_test_whatsapp())
    if args.calibrate:
        sys.exit(_run_calibrate())
    sys.exit(_run_headless())


if __name__ == "__main__":
    main()
