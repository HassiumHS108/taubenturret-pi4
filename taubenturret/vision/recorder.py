# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Derived from taubenturret (Copyright (C) 2026 Michael Weber), GPL-3.0.

"""
Shot-only hardware H.264 circular pre-roll recorder for Raspberry Pi 4.

Continuously encodes the main camera stream into a tiny RAM ring buffer (~1 MB)
using the Pi 4's VideoCore VI hardware H.264 encoder. Disk writes ONLY happen when
a pigeon is actually targeted/deterred, saving 4s pre-roll + 5s post-roll to MP4
via fast stream-copy muxing (`ffmpeg -c:v copy -movflags +faststart`).
"""

from __future__ import annotations

import logging
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from taubenturret import config
from taubenturret.utils.system_health import prune_old_recordings

try:
    from picamera2.encoders import H264Encoder
    from picamera2.outputs import CircularOutput
except ImportError:
    H264Encoder = None
    CircularOutput = None

logger = logging.getLogger(__name__)


class ShotRecorder:
    """Hardware H.264 CircularOutput recorder that only flushes MP4 clips on confirmed shots."""

    def __init__(self, on_clip_saved: Callable[[Path, dict[str, Any]], None] | None = None) -> None:
        self.enabled = config.RECORD_ON_SHOT
        self.record_dir = config.RECORD_DIRECTORY
        self.on_clip_saved = on_clip_saved

        self._lock = threading.Lock()
        self._encoder: Any = None
        self._circular: Any = None
        self._encoder_running = False

        self._saving_clip = False
        self._current_h264_path: Path | None = None
        self._current_meta: dict[str, Any] = {}
        self._stop_deadline: float = 0.0
        self._stop_timer: threading.Timer | None = None
        self._mux_threads: list[threading.Thread] = []

        if self.enabled:
            self.record_dir.mkdir(parents=True, exist_ok=True)

    def start_buffer(self, picam2: Any) -> None:
        """Start the hardware H.264 RAM ring buffer (call at startup and dawn resume)."""
        if not self.enabled or picam2 is None or H264Encoder is None or CircularOutput is None:
            return
        with self._lock:
            if self._encoder_running:
                return
            buffersize = max(10, int(config.CAM_FPS * config.RECORD_PREROLL_SECONDS))
            self._encoder = H264Encoder(bitrate=config.RECORD_BITRATE)
            self._circular = CircularOutput(buffersize=buffersize)
            picam2.start_encoder(self._encoder, self._circular)
            self._encoder_running = True
            logger.info(
                f"Hardware H.264 circular pre-roll buffer started ({config.RECORD_PREROLL_SECONDS}s in RAM)."
            )

    def stop_buffer(self, picam2: Any) -> None:
        """Stop the hardware H.264 encoder (call on night sleep or shutdown)."""
        self.finalize_active_clip()
        with self._lock:
            if not self._encoder_running:
                return
            try:
                if picam2 is not None:
                    picam2.stop_encoder()
            except Exception:
                logger.debug("Ignored error stopping H.264 encoder.", exc_info=True)
            self._encoder_running = False
            self._encoder = None
            self._circular = None

    def trigger_shot_clip(self, meta: dict[str, Any] | None = None) -> Path | None:
        """
        Dump the pre-roll RAM buffer to disk and record `RECORD_POSTROLL_SECONDS` after the shot.

        If a shot clip is already actively recording, simply extends its stop deadline.
        """
        if not self.enabled:
            return None

        with self._lock:
            if not self._encoder_running or self._circular is None:
                return None

            now = time.monotonic()
            self._stop_deadline = now + config.RECORD_POSTROLL_SECONDS

            if not self._saving_clip:
                timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                h264_path = self.record_dir / f"shot_{timestamp}.h264.tmp"
                self._current_h264_path = h264_path
                self._current_meta = dict(meta or {})
                self._circular.fileoutput = str(h264_path)
                self._circular.start()
                self._saving_clip = True
                logger.info(f"Recording shot clip (with {config.RECORD_PREROLL_SECONDS}s pre-roll): {h264_path.name}")
            elif meta:
                self._current_meta.update(meta)

            if self._stop_timer is not None:
                self._stop_timer.cancel()
            self._stop_timer = threading.Timer(config.RECORD_POSTROLL_SECONDS, self._check_finalize)
            self._stop_timer.daemon = True
            self._stop_timer.start()
            return self._current_h264_path

    def _check_finalize(self) -> None:
        remaining = 0.0
        with self._lock:
            if not self._saving_clip:
                return
            remaining = self._stop_deadline - time.monotonic()
            if remaining > 0.1:
                self._stop_timer = threading.Timer(remaining, self._check_finalize)
                self._stop_timer.daemon = True
                self._stop_timer.start()
                return
        self.finalize_active_clip()

    def finalize_active_clip(self) -> None:
        """Close the active .h264 file and launch background MP4 stream-copy muxing."""
        with self._lock:
            if not self._saving_clip:
                return
            self._saving_clip = False
            if self._stop_timer is not None:
                self._stop_timer.cancel()
                self._stop_timer = None
            try:
                if self._circular is not None:
                    self._circular.stop()
            except Exception:
                logger.debug("Ignored error stopping CircularOutput file write.", exc_info=True)
            h264_path = self._current_h264_path
            meta = dict(self._current_meta)
            self._current_h264_path = None
            self._current_meta = {}

        if h264_path is not None:
            t = threading.Thread(target=self._mux_to_mp4, args=(h264_path, meta), name="mp4-mux", daemon=True)
            self._mux_threads.append(t)
            t.start()
            self._mux_threads = [th for th in self._mux_threads if th.is_alive()]

    def _mux_to_mp4(self, h264_path: Path, meta: dict[str, Any]) -> None:
        if not h264_path.exists():
            return

        mp4_path = Path(str(h264_path).replace(".h264.tmp", ".mp4"))
        mp4_tmp = Path(str(mp4_path) + ".tmp")

        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "h264",
            "-r",
            str(config.CAM_FPS),
            "-i",
            str(h264_path),
            "-c:v",
            "copy",
            "-movflags",
            "+faststart",
            "-f",
            "mp4",
            str(mp4_tmp),
        ]
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            mp4_tmp.rename(mp4_path)
            h264_path.unlink(missing_ok=True)
            logger.info(f"Saved shot video: {mp4_path}")
            prune_old_recordings(self.record_dir, config.RECORD_MAX_FILES)
            if self.on_clip_saved is not None:
                self.on_clip_saved(mp4_path, meta)
        except FileNotFoundError:
            logger.error("FFmpeg not installed (`sudo apt install ffmpeg`). Keeping raw .h264 clip.")
            h264_path.rename(Path(str(h264_path).replace(".tmp", "")))
        except subprocess.CalledProcessError as e:
            logger.error(f"FFmpeg muxing failed: {e.stderr.decode('utf-8', errors='replace')[:300]}")
            mp4_tmp.unlink(missing_ok=True)
            h264_path.rename(Path(str(h264_path).replace(".tmp", "")))

    def close(self, picam2: Any = None) -> None:
        self.stop_buffer(picam2)
        for t in self._mux_threads:
            if t.is_alive():
                t.join(timeout=10.0)
