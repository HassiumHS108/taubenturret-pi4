# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""
On-demand FastAPI server for day-1 calibration (`taubenturret --calibrate`).

Provides:
  - Still snapshot refresh from the camera (low overhead, no continuous livestream)
  - Polygon target-zone editor saving normalized vertices to `zone.json`
  - Click-to-aim servo testing & pan/tilt park
  - One-click hardware tests for water relay, frost buzzer, DS18B20 temp, and CallMeBot WhatsApp
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from taubenturret import config
from taubenturret.hardware.temp_sensor import FrostGuard
from taubenturret.hardware.turret_controller import TurretController
from taubenturret.notify.callmebot import CallMeBotNotifier
from taubenturret.utils.zone_mask import TargetZoneMask
from taubenturret.vision.mapping_utils import coords_to_angle
from taubenturret.vision.video_pipeline import VideoPipeline

logger = logging.getLogger(__name__)


class ZonePayload(BaseModel):
    polygon: list[tuple[float, float]]


class AimPayload(BaseModel):
    pct_x: float
    pct_y: float


def run_calibration_server(
    video_pipeline: VideoPipeline,
    turret_controller: TurretController,
    zone_mask: TargetZoneMask,
    frost_guard: FrostGuard,
    notifier: CallMeBotNotifier,
) -> None:
    """Launch temporary calibration UI until interrupted with Ctrl+C."""
    try:
        import uvicorn
        from fastapi import FastAPI, HTTPException
        from fastapi.responses import HTMLResponse, Response
    except ImportError as e:
        msg = "Calibration UI requires fastapi & uvicorn. Install via: pip install -e '.[calibrate]'"
        raise RuntimeError(msg) from e

    video_pipeline.enable_preview_frames(True)
    app = FastAPI(title="TaubenTurret Pi 4 — Calibration")
    html_path = Path(__file__).parent / "calibrate.html"

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return html_path.read_text(encoding="utf-8")

    @app.get("/api/snapshot")
    def snapshot() -> Response:
        jpeg = video_pipeline.get_preview_jpeg()
        if jpeg is None:
            raise HTTPException(status_code=503, detail="Waiting for first camera frame...")
        return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        temp_c = frost_guard.poll_once() if frost_guard.enabled else None
        return {
            "polygon": zone_mask.points,
            "temperature_c": temp_c,
            "is_frost": frost_guard.is_frost,
            "frost_threshold_c": frost_guard.frost_temp_c,
            "cam_res": list(config.CAM_RES),
            "callmebot_enabled": notifier.enabled,
        }

    @app.post("/api/zone")
    def save_zone(payload: ZonePayload) -> dict[str, Any]:
        if len(payload.polygon) not in (0,) and len(payload.polygon) < 3:
            raise HTTPException(status_code=400, detail="Polygon needs at least 3 vertices (or 0 to clear).")
        zone_mask.save(payload.polygon)
        return {"saved": True, "vertices": len(zone_mask.points)}

    @app.post("/api/aim")
    def test_aim(payload: AimPayload) -> dict[str, Any]:
        x = max(0.0, min(1.0, payload.pct_x)) * config.CAM_RES[0]
        y = max(0.0, min(1.0, payload.pct_y)) * config.CAM_RES[1]
        phi, theta = coords_to_angle(x, y, config.CAM_RES)
        travel = turret_controller.aim_at(phi, theta)
        return {"phi": round(phi, 2), "theta": round(theta, 2), "travel_sec": round(travel, 2)}

    @app.post("/api/park")
    def park() -> dict[str, bool]:
        turret_controller.park(detach=True)
        return {"parked": True}

    @app.post("/api/test/water")
    def test_water() -> dict[str, Any]:
        if frost_guard.is_frost:
            raise HTTPException(status_code=409, detail="Frost guard active (< 2 °C): water relay blocked!")
        fired = turret_controller.test_water()
        return {"fired": fired}

    @app.post("/api/test/buzzer")
    def test_buzzer() -> dict[str, Any]:
        return {"buzzed": turret_controller.test_buzzer()}

    @app.post("/api/test/whatsapp")
    def test_whatsapp() -> dict[str, Any]:
        ok = notifier.send_text_sync("TaubenTurret Pi 4 calibration test message: CallMeBot is connected!")
        if not ok:
            raise HTTPException(status_code=502, detail="CallMeBot request failed; check .env phone & apikey.")
        return {"sent": True}

    logger.info(
        f"Calibration UI running at http://{config.CALIBRATE_HOST}:{config.CALIBRATE_PORT} — press Ctrl+C when done."
    )
    try:
        uvicorn.run(app, host=config.CALIBRATE_HOST, port=config.CALIBRATE_PORT, log_level="warning")
    finally:
        video_pipeline.enable_preview_frames(False)
