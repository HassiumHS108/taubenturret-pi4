# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""Async CallMeBot WhatsApp text notifier (shot alerts + optional clip URL + frost warnings)."""

from __future__ import annotations

import logging
import queue
import threading
import time
import urllib.parse
from pathlib import Path

import requests

from taubenturret import config

logger = logging.getLogger(__name__)

CALLMEBOT_ENDPOINT = "https://api.callmebot.com/whatsapp.php"


class CallMeBotNotifier:
    """
    Non-blocking CallMeBot WhatsApp notification client.

    Note: CallMeBot's free WhatsApp API supports text messages only (no direct MP4 upload).
    When CLIP_BASE_URL is configured alongside CLIP_SERVER_ENABLED=True, each shot alert
    includes a direct 1-tap link to play/download the recorded MP4 clip over your LAN or Tailscale.
    """

    def __init__(
        self,
        enabled: bool | None = None,
        phone: str | None = None,
        apikey: str | None = None,
        min_interval_sec: float | None = None,
        frost_cooldown_sec: float | None = None,
        clip_base_url: str | None = None,
        clip_token: str | None = None,
        start_worker: bool = True,
    ) -> None:
        self.enabled = config.CALLMEBOT_ENABLED if enabled is None else enabled
        self.phone = config.CALLMEBOT_PHONE if phone is None else phone
        self.apikey = config.CALLMEBOT_APIKEY if apikey is None else apikey
        self.min_interval_sec = config.CALLMEBOT_MIN_INTERVAL_SEC if min_interval_sec is None else min_interval_sec
        self.frost_cooldown_sec = (
            config.CALLMEBOT_FROST_ALERT_COOLDOWN_SEC if frost_cooldown_sec is None else frost_cooldown_sec
        )
        self.clip_base_url = (config.CLIP_BASE_URL if clip_base_url is None else clip_base_url).rstrip("/")
        self.clip_token = config.CLIP_SERVER_TOKEN if clip_token is None else clip_token

        self._last_shot_alert: float = 0.0
        self._last_frost_alert: float = 0.0
        self._queue: queue.Queue[str | None] = queue.Queue(maxsize=20)
        self._session = requests.Session()
        self._worker: threading.Thread | None = None

        if self.enabled and (not self.phone or not self.apikey):
            logger.warning("CALLMEBOT_ENABLED=True, but CALLMEBOT_PHONE or CALLMEBOT_APIKEY is missing. Disabling.")
            self.enabled = False

        if self.enabled and start_worker:
            self._worker = threading.Thread(target=self._run_worker, name="callmebot-worker", daemon=True)
            self._worker.start()

    def build_clip_url(self, clip_path: Path | None) -> str | None:
        """Build an optional 1-tap LAN/Tailscale URL to the saved MP4 clip."""
        if not clip_path or not self.clip_base_url:
            return None
        filename = urllib.parse.quote(clip_path.name)
        url = f"{self.clip_base_url}/clips/{filename}"
        if self.clip_token:
            url += f"?token={urllib.parse.quote(self.clip_token)}"
        return url

    def notify_shot(
        self,
        mode: str,
        confidence: float,
        temp_c: float | None = None,
        clip_path: Path | None = None,
    ) -> bool:
        """Queue a rate-limited WhatsApp notification after a pigeon deterrent event."""
        if not self.enabled:
            return False

        now = time.monotonic()
        if self._last_shot_alert > 0 and (now - self._last_shot_alert) < self.min_interval_sec:
            logger.debug("Skipping CallMeBot shot alert due to cooldown.")
            return False
        self._last_shot_alert = now

        action_label = "Water fired" if mode == "water" else "Frost buzzer triggered"
        parts = [
            f"TaubenTurret: {action_label}!",
            f"Target: bird ({confidence * 100:.0f}% conf)",
        ]
        if temp_c is not None:
            parts.append(f"Outdoor temp: {temp_c:.1f} C")
        if clip_path is not None:
            parts.append(f"Saved clip: {clip_path.name}")
            clip_url = self.build_clip_url(clip_path)
            if clip_url:
                parts.append(f"Watch clip: {clip_url}")

        return self._enqueue("\n".join(parts))

    def notify_frost(self, temp_c: float, buzzer_active: bool) -> bool:
        """Queue a rate-limited WhatsApp frost warning (max once per 12h by default)."""
        if not self.enabled:
            return False

        now = time.monotonic()
        if self._last_frost_alert > 0 and (now - self._last_frost_alert) < self.frost_cooldown_sec:
            return False
        self._last_frost_alert = now

        fallback = "Buzzer fallback is active." if buzzer_active else "Turret is paused."
        msg = (
            f"TaubenTurret FROST GUARD: Outdoor temperature is {temp_c:.1f} C.\n"
            f"Water firing is DISABLED to prevent freeze damage. Please drain the water gun!\n"
            f"{fallback}"
        )
        return self._enqueue(msg)

    def send_text_sync(self, text: str, timeout: float = 10.0) -> bool:
        """Send a single CallMeBot WhatsApp text message synchronously."""
        if not self.phone or not self.apikey:
            logger.error("CallMeBot credentials not configured (CALLMEBOT_PHONE / CALLMEBOT_APIKEY).")
            return False

        params = {
            "phone": self.phone,
            "text": text,
            "apikey": self.apikey,
        }
        try:
            resp = self._session.get(CALLMEBOT_ENDPOINT, params=params, timeout=timeout)
            if resp.status_code == 200:
                logger.info("CallMeBot WhatsApp notification sent.")
                return True
            logger.warning(f"CallMeBot API returned HTTP {resp.status_code}: {resp.text[:200]}")
        except requests.RequestException:
            logger.exception("Failed to reach CallMeBot API.")
        return False

    def _enqueue(self, message: str) -> bool:
        try:
            self._queue.put_nowait(message)
            return True
        except queue.Full:
            logger.warning("CallMeBot notification queue full; dropping message.")
            return False

    def _run_worker(self) -> None:
        while True:
            msg = self._queue.get()
            if msg is None:
                break
            self.send_text_sync(msg)

    def close(self) -> None:
        """Shut down the background worker cleanly."""
        if self._worker and self._worker.is_alive():
            try:
                self._queue.put_nowait(None)
            except queue.Full:
                pass
            self._worker.join(timeout=3.0)
        self._session.close()
