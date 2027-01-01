# TaubenTurret Pi 4

Standalone, on-device automated pigeon deterrent running **100% on a Raspberry Pi 4**—no external AI server, no 3D printer required, no always-on livestream, and built for year-round outdoor German weather.

> Derived from [MLWeber/taubenturret](https://github.com/MLWeber/taubenturret) (GPL-3.0) and heavily upgraded for standalone Raspberry Pi 4 operation.

## Key Upgrades Over Upstream

- **No External Server / GPU**: Replaces the separate `taubenturret-backend` FastAPI + OpenVINO server with in-process **Ultralytics NCNN** (`yolo26n` / `yolo11n`, `imgsz=416`) running directly on the Pi 4 CPU (~150–200 ms per check, motion-gated).
- **Double Safety Interlocks**:
  - **Person-in-frame interlock**: Checks for COCO class `person` (both in the motion crop and across the full frame right before firing) so a stationary person on your balcony always blocks firing.
  - **Balcony Target-Zone Polygon (`zone.json`)**: Only fires when the bird's center is inside your drawn balcony boundary—never at neighbors or the street.
- **German Winter Frost Guard + Piezo Buzzer Fallback**: Reads a €2 waterproof **DS18B20** sensor on GPIO 4. Below `2.0 °C`, water firing is automatically locked out, a CallMeBot frost alert warns you to drain the water gun, and detections trigger startling piezo buzzer bursts instead.
- **Shot-Only Hardware H.264 Recording**: Uses the Pi 4's hardware H.264 encoder into a ~4 s RAM `CircularOutput` pre-roll buffer. Disk writes happen **only when a bird is actually targeted/deterred**, muxed cleanly to `.mp4` (`ffmpeg -c:v copy -movflags +faststart`) with automatic old-clip pruning.
- **Headless by Default + On-Demand Calibration**: Normal mode runs completely headless (no webserver, no livestream). Run `make calibrate` on day 1 to open a temporary browser UI for drawing your balcony polygon, click-to-aim servo testing, and hardware checks.
- **Solar Daylight Scheduling**: Pure-Python NOAA solar elevation schedule puts the camera, H.264 encoder, and servos into silent sleep at night (no false triggers from headlights or shadows).
- **CallMeBot WhatsApp Alerts**: Zero-daemon HTTPS alerts to your phone on every shot and frost event. Because CallMeBot supports text messages only, an optional zero-idle-CPU static clip server (`CLIP_SERVER_ENABLED=True`) lets each WhatsApp message include a **1-tap LAN/Tailscale link** to play the saved `.mp4` clip.
- **OV5647 Camera Ready**: Pre-calibrated defaults for budget OV5647 Pi camera clones (`2592×1944`, `53.5°×41.4°` FOV, `dtoverlay=ov5647`), with easy `.env` presets for Pi Camera v2 / v3.

## Quickstart on Raspberry Pi 4 (64-bit Raspberry Pi OS Lite)

```bash
git clone https://github.com/HassiumHS108/taubenturret-pi4.git
cd taubenturret-pi4
./deploy/install.sh
sudo reboot
```

After reboot:

1. **Configure `.env`**:
   ```bash
   nano .env
   ```
   Set your German city coordinates (`LOCATION_LAT`, `LOCATION_LON`), your CallMeBot credentials (`CALLMEBOT_ENABLED=True`, `CALLMEBOT_PHONE`, `CALLMEBOT_APIKEY`), and (optionally) `CLIP_SERVER_ENABLED=True` + `CLIP_BASE_URL`.
2. **Test CallMeBot**:
   ```bash
   make test-whatsapp
   ```
3. **Run Day-1 Calibration UI** (draw balcony zone + test aim/relay/buzzer):
   ```bash
   make calibrate
   ```
   Open `http://<pi-ip>:8080` in your browser, draw your balcony polygon, click **Save Zone**, test servos/relay/buzzer, then stop with `Ctrl+C`.
4. **Enable 24/7 Headless Auto-Start**:
   ```bash
   sudo systemctl enable --now taubenturret
   journalctl -u taubenturret -f
   ```

## Full Hardware BOM, Wiring & No-3D-Print Build Guide

See **[BUILD_GUIDE.md](BUILD_GUIDE.md)** for:
- Complete **< €100 German-sourced Bill of Materials** (tailored to your Raspberry Pi 4 + 42 cm AJT108 electric water gun)
- Wiring diagram (12 V indoor-to-outdoor power, dual buck converters, common GND, GPIO 2/4/18/19/27)
- No-3D-print mechanical mounting for the balanced AJT108 gun, balcony railing clamp, and IP65 junction box
- CallMeBot & optional Tailscale 1-tap video clip setup

## Architecture

```
OV5647 Camera (picamera2, 10 FPS)
   ├── lores (640x480 YUV) -> 320x240 grayscale MotionDetector (10 Hz)
   │                             └── motion active? -> crop 640x480 -> LocalTargetDetector (NCNN YOLO, ~2.5 Hz)
   │                                                      ├── person in crop or full frame? -> BLOCK
   │                                                      ├── bird outside zone.json?      -> IGNORE
   │                                                      └── bird inside zone -> coords_to_angle()
   │                                                             ├── temp > 2°C  -> Aim servos + Fire Water Relay (GPIO 2)
   │                                                             └── temp <= 2°C -> Sound Frost Buzzer (GPIO 27)
   └── main (1280x960 YUV) -> Hardware H.264 CircularOutput (4s RAM pre-roll)
                                 └── on shot -> flush + 5s post-roll -> ffmpeg MP4 -> CallMeBot WhatsApp alert (+ clip link)
```

## License

Licensed under **GNU General Public License v3.0 (GPL-3.0)** — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
