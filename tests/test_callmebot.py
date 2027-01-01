from pathlib import Path
from unittest.mock import MagicMock

import requests

from taubenturret.notify.callmebot import CALLMEBOT_ENDPOINT, CallMeBotNotifier
from taubenturret.notify.clip_server import ClipFileServer


def test_callmebot_builds_clip_url_and_respects_cooldown() -> None:
    notifier = CallMeBotNotifier(
        enabled=True,
        phone="+491701234567",
        apikey="secret123",
        min_interval_sec=60.0,
        clip_base_url="http://taubenturret.local:8082",
        clip_token="tok99",
        start_worker=False,
    )
    clip = Path("recordings/shot_2026-06-01_08-15-00.mp4")
    assert notifier.build_clip_url(clip) == "http://taubenturret.local:8082/clips/shot_2026-06-01_08-15-00.mp4?token=tok99"

    assert notifier.notify_shot(mode="water", confidence=0.88, temp_c=19.4, clip_path=clip) is True
    # Second call inside cooldown should be suppressed
    assert notifier.notify_shot(mode="water", confidence=0.91, temp_c=19.4, clip_path=clip) is False

    queued_msg = notifier._queue.get_nowait()
    assert queued_msg is not None
    assert "Water fired" in queued_msg
    assert "88%" in queued_msg
    assert "19.4 C" in queued_msg
    assert "http://taubenturret.local:8082/clips/shot_2026-06-01_08-15-00.mp4?token=tok99" in queued_msg


def test_callmebot_send_text_sync_uses_official_endpoint() -> None:
    notifier = CallMeBotNotifier(enabled=True, phone="+491701234567", apikey="abc", start_worker=False)
    fake_resp = MagicMock(status_code=200, text="Message queued")
    notifier._session.get = MagicMock(return_value=fake_resp)

    assert notifier.send_text_sync("Hello pigeon") is True
    notifier._session.get.assert_called_once_with(
        CALLMEBOT_ENDPOINT,
        params={"phone": "+491701234567", "text": "Hello pigeon", "apikey": "abc"},
        timeout=10.0,
    )


def test_clip_file_server_serves_mp4_with_token_and_blocks_traversal(tmp_path: Path) -> None:
    mp4 = tmp_path / "shot_test.mp4"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    secret = tmp_path / "secret.txt"
    secret.write_text("nope", encoding="utf-8")

    server = ClipFileServer(record_dir=tmp_path, host="127.0.0.1", port=0, token="mysecret")
    server.start()
    assert server._server is not None
    port = server._server.server_address[1]
    try:
        # Missing token -> 401
        r_unauth = requests.get(f"http://127.0.0.1:{port}/clips/shot_test.mp4", timeout=3)
        assert r_unauth.status_code == 401

        # Valid token + mp4 -> 200
        r_ok = requests.get(f"http://127.0.0.1:{port}/clips/shot_test.mp4?token=mysecret", timeout=3)
        assert r_ok.status_code == 200
        assert r_ok.headers["Content-Type"] == "video/mp4"
        assert r_ok.content == b"\x00\x00\x00\x18ftypmp42"

        # Non-mp4 / traversal -> 400
        r_bad = requests.get(f"http://127.0.0.1:{port}/clips/secret.txt?token=mysecret", timeout=3)
        assert r_bad.status_code == 400
    finally:
        server.close()
