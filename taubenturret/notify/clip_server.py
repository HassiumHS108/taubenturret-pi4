# taubenturret-pi4 — Standalone Raspberry Pi 4 automated pigeon deterrent.
# Licensed under GPL-3.0.

"""
Optional ultra-lightweight static clip server (Python stdlib http.server).

Consumes zero CPU when idle (no livestream, no encoding). Serves only saved MP4
clips under `/clips/<filename>.mp4` so CallMeBot WhatsApp alerts can include a
1-tap playback/download link on your home Wi-Fi or Tailscale network.
"""

from __future__ import annotations

import hmac
import logging
import threading
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from taubenturret import config

logger = logging.getLogger(__name__)


def _make_handler(record_dir: Path, token: str) -> type[BaseHTTPRequestHandler]:
    resolved_root = record_dir.resolve()

    class ClipHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            logger.debug("ClipServer: " + format % args)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            if token:
                query = urllib.parse.parse_qs(parsed.query)
                supplied = query.get("token", [""])[0]
                if not hmac.compare_digest(supplied, token):
                    self.send_error(HTTPStatus.UNAUTHORIZED, "Invalid or missing token")
                    return

            if not parsed.path.startswith("/clips/"):
                self.send_error(HTTPStatus.NOT_FOUND, "Not found")
                return

            rel_name = urllib.parse.unquote(parsed.path[len("/clips/") :])
            if "/" in rel_name or "\\" in rel_name or not rel_name.endswith(".mp4"):
                self.send_error(HTTPStatus.BAD_REQUEST, "Invalid clip filename")
                return

            target = (resolved_root / rel_name).resolve()
            if target.parent != resolved_root or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "Clip not found")
                return

            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            self.wfile.write(data)

    return ClipHandler


class ClipFileServer:
    """Background stdlib HTTP server exposing saved shot MP4 clips only."""

    def __init__(
        self,
        record_dir: Path | None = None,
        host: str | None = None,
        port: int | None = None,
        token: str | None = None,
    ) -> None:
        self.record_dir = record_dir or config.RECORD_DIRECTORY
        self.host = host or config.CLIP_SERVER_HOST
        self.port = config.CLIP_SERVER_PORT if port is None else port
        self.token = config.CLIP_SERVER_TOKEN if token is None else token
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self.record_dir.mkdir(parents=True, exist_ok=True)
        handler = _make_handler(self.record_dir, self.token)
        self._server = ThreadingHTTPServer((self.host, self.port), handler)
        self._thread = threading.Thread(target=self._server.serve_forever, name="clip-file-server", daemon=True)
        self._thread.start()
        logger.info(f"Static clip server listening on http://{self.host}:{self.port}/clips/<file>.mp4")

    def close(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
