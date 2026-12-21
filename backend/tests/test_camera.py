"""Unit tests for Faz 03 camera validation, providers, and StreamManager."""

import asyncio
import time

import pytest

from app.services.camera import (
    CameraValidationError,
    DemoCameraProvider,
    IPWebcamProvider,
    StreamManager,
    validate_camera_source,
    validate_camera_url,
    validate_usb_device_index,
)


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "file:///etc/passwd",
        "ftp://192.168.1.50/stream",
        "gopher://127.0.0.1:70/1",
        "javascript:alert(1)",
        "http://169.254.169.254/latest/meta-data/",
        "https://169.254.0.1/video",
        "http://0.0.0.0:8080/video",
        "http://[::]:8080/video",
        "http://[fe80::1]/video",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://192.168.1.10:99999/video",
        "192.168.1.10:8080/video",
    ],
)
def test_ssrf_and_invalid_urls_are_rejected(bad_url: str) -> None:
    """SSRF targets, cloud metadata IPs, and disallowed schemes must be blocked."""
    with pytest.raises(CameraValidationError):
        validate_camera_url(bad_url)


@pytest.mark.parametrize(
    "good_url",
    [
        "http://192.168.1.100:8080/video",
        "https://10.0.0.25:8443/mjpeg",
        "http://172.16.5.12:8080/shot.jpg",
        "http://127.0.0.1:8080/video",
        "http://localhost:8080/video",
        "rtsp://192.168.1.50:554/h264_ulaw.sdp",
    ],
)
def test_valid_local_and_rtsp_urls_are_allowed(good_url: str) -> None:
    """Local network IP webcam and RTSP URLs must pass validation."""
    assert validate_camera_url(good_url) == good_url


@pytest.mark.parametrize("valid_idx", [0, 1, 2, 3, 4, "0", "4", ""])
def test_usb_device_index_valid(valid_idx: int | str) -> None:
    """USB device indices 0..4 (int or numeric string) are accepted."""
    result = validate_usb_device_index(valid_idx)
    assert 0 <= result <= 4


@pytest.mark.parametrize("bad_idx", [-1, 5, 99, "abc", "-1", "5", True, False])
def test_usb_device_index_invalid(bad_idx: object) -> None:
    """Out-of-range, non-numeric, or boolean USB indices are rejected."""
    with pytest.raises(CameraValidationError):
        validate_usb_device_index(bad_idx)  # type: ignore[arg-type]


def test_validate_camera_source_enforces_scheme_per_type() -> None:
    """ip_webcam only allows http/https; rtsp only allows rtsp."""
    with pytest.raises(CameraValidationError):
        validate_camera_source("ip_webcam", "rtsp://192.168.1.10:554/stream")
    with pytest.raises(CameraValidationError):
        validate_camera_source("rtsp", "http://192.168.1.10:8080/video")
    assert validate_camera_source("demo", "") == ("demo", None)
    assert validate_camera_source("usb", "2") == ("usb", 2)


def test_ip_webcam_provider_masks_credentials_in_status() -> None:
    """Embedded URL credentials must never appear in provider status."""
    provider = IPWebcamProvider("http://admin:supersecret@192.168.1.55:8080/video")
    status = provider.get_status()
    assert "supersecret" not in str(status["target"])
    assert "admin" not in str(status["target"])
    assert "192.168.1.55:8080" in str(status["target"])


def test_demo_camera_provider_generates_continuous_frames() -> None:
    """DemoCameraProvider works with zero external files and produces valid BGR frames."""
    provider = DemoCameraProvider(width=640, height=360)
    assert provider.connect() is True

    frame1 = provider.read_frame()
    frame2 = provider.read_frame()
    assert frame1 is not None
    assert frame2 is not None
    assert frame1.shape == (360, 640, 3)
    assert frame2.shape == (360, 640, 3)
    assert provider.get_status()["frame_index"] == 2

    provider.release()
    assert provider.get_status()["connected"] is False


def test_stream_manager_produces_resized_jpeg_and_fps() -> None:
    """StreamManager captures in background thread, resizes, and encodes JPEG."""
    manager = StreamManager(
        source_type="demo",
        target_width=800,
        target_height=450,
        target_fps=20,
    )
    manager.start()
    try:
        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            status = manager.get_status()
            if status["frame_count"] >= 4 and status["actual_fps"] > 0:
                break
            time.sleep(0.05)

        status = manager.get_status()
        assert status["running"] is True
        assert status["resolution"] == "800x450"
        assert status["frame_count"] >= 4
        assert status["actual_fps"] > 0

        frame = manager.get_latest_frame()
        assert frame is not None
        assert frame.shape == (450, 800, 3)

        jpeg = manager.get_latest_jpeg()
        assert jpeg is not None
        assert jpeg.startswith(b"\xff\xd8")
        assert jpeg.endswith(b"\xff\xd9")
    finally:
        manager.stop()

    assert manager.is_running is False


def test_stream_manager_switch_source_preserves_stream_on_ssrf_error() -> None:
    """Invalid switch_source raises CameraValidationError without killing active stream."""
    manager = StreamManager(source_type="demo", target_fps=15)
    manager.start()
    try:
        time.sleep(0.2)
        with pytest.raises(CameraValidationError):
            manager.switch_source("ip_webcam", "http://169.254.169.254/latest/meta-data/")

        assert manager.is_running is True
        new_status = manager.switch_source("demo", "")
        assert new_status["source_type"] == "demo"
        assert new_status["connected"] is True
    finally:
        manager.stop()


def test_stream_manager_does_not_block_asyncio_event_loop() -> None:
    """MJPEG async generator yields frames without blocking concurrent asyncio tasks."""

    async def _run() -> list[bytes]:
        manager = StreamManager(source_type="demo", target_fps=20)
        manager.start()
        collected: list[bytes] = []
        tick_count = 0

        async def _ticker() -> None:
            nonlocal tick_count
            for _ in range(5):
                await asyncio.sleep(0.02)
                tick_count += 1

        try:
            ticker_task = asyncio.create_task(_ticker())
            async for chunk in manager.generate_mjpeg_frames():
                collected.append(chunk)
                if len(collected) >= 3:
                    break
            await ticker_task
            assert tick_count == 5
            return collected
        finally:
            manager.stop()

    chunks = asyncio.run(_run())
    assert len(chunks) == 3
    assert all(chunk.startswith(b"--frame\r\nContent-Type: image/jpeg") for chunk in chunks)
