"""Comprehensive security hardening test suite for Faz 15."""

from __future__ import annotations

import logging
import socket
from pathlib import Path
from unittest.mock import patch

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.logging import JsonFormatter, mask_sensitive_text
from app.core.rate_limit import limiter
from app.main import app
from app.services.camera.providers import IPWebcamProvider
from app.services.camera.validator import (
    CameraValidationError,
    validate_camera_url,
    validate_http_redirects,
)
from app.services.hardware.arduino_bridge import (
    MAX_SERIAL_LINE_LENGTH,
    parse_telemetry_line,
)
from app.services.vision.roi_manager import ROIManager


def _auth_headers() -> dict[str, str]:
    token = get_settings().api_token
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _reset_rate_limiter_storage():
    limiter.reset()
    yield
    limiter.reset()


def test_ssrf_blocks_dangerous_schemes_metadata_dns_rebinding_and_redirects() -> None:
    """SSRF validator blocks non-HTTP(S)/RTSP schemes, cloud metadata, DNS rebinding, and redirects."""
    for bad_url in (
        "file:///etc/passwd",
        "ftp://192.168.1.10/video",
        "gopher://127.0.0.1:6379/_INFO",
        "javascript:alert(1)",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://0.0.0.0:8080/video",
    ):
        with pytest.raises(CameraValidationError):
            validate_camera_url(bad_url)

    # DNS rebinding simulation: hostname resolves to 169.254.169.254
    fake_addrinfo = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 80))
    ]
    with patch("app.services.camera.validator.socket.getaddrinfo", return_value=fake_addrinfo):
        with pytest.raises(CameraValidationError):
            validate_camera_url("http://rebind.attacker.example/video")

    # HTTP redirect to metadata IP must be blocked
    redirect_response = httpx.Response(
        302,
        headers={"location": "http://169.254.169.254/latest/meta-data/"},
        request=httpx.Request("HEAD", "http://192.168.1.50:8080/video"),
    )
    with patch("app.services.camera.validator.httpx.Client.head", return_value=redirect_response):
        with pytest.raises(CameraValidationError):
            validate_http_redirects("http://192.168.1.50:8080/video")


def test_ip_webcam_provider_rejects_oversized_frames() -> None:
    """IPWebcamProvider drops frames exceeding max_frame_bytes / max_frame_pixels."""
    provider = IPWebcamProvider(
        "http://192.168.1.50:8080/video",
        max_frame_bytes=1024,
    )

    class _FakeCap:
        def isOpened(self) -> bool:
            return True

        def read(self):
            return True, np.zeros((100, 100, 3), dtype=np.uint8)

        def release(self) -> None:
            pass

    provider._cap = _FakeCap()  # type: ignore[assignment]
    provider._connected = True
    assert provider.read_frame() is None
    assert provider._connected is False


def test_pydantic_extra_forbid_and_bounds_validation() -> None:
    """Endpoints reject unknown extra fields and out-of-range coordinates with 422."""
    headers = _auth_headers()
    with TestClient(app) as client:
        r1 = client.post(
            "/api/barrier/control",
            headers=headers,
            json={"action": "open", "extra_field": "malicious"},
        )
        assert r1.status_code == 422

        r2 = client.post(
            "/api/camera/validate",
            headers=headers,
            json={"source_type": "demo", "source_url": "", "unexpected": 123},
        )
        assert r2.status_code == 422

        r3 = client.put(
            "/api/roi",
            headers=headers,
            json={
                "rois": {
                    "P1": [[0.0, 0.0], [1.5, 0.0], [0.5, 0.5]],
                    "P2": [[0.2, 0.2], [0.4, 0.2], [0.4, 0.4]],
                    "P3": [[0.5, 0.2], [0.7, 0.2], [0.7, 0.4]],
                    "P4": [[0.7, 0.2], [0.9, 0.2], [0.9, 0.4]],
                }
            },
        )
        assert r3.status_code == 422


def test_write_endpoints_require_auth_and_security_headers_present() -> None:
    """Protected write endpoints reject unauthenticated calls and responses include security headers."""
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert health.headers["X-Frame-Options"] == "DENY"
        assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "default-src 'self'" in health.headers["Content-Security-Policy"]
        assert "camera=()" in health.headers["Permissions-Policy"]

        assert client.put("/api/roi", json={"rois": {}}).status_code == 401
        assert client.post("/api/roi/reset").status_code == 401
        assert client.post("/api/analytics/predict/retrain").status_code == 401


def test_rate_limiting_returns_429_and_mjpeg_concurrency_limit() -> None:
    """Exceeding endpoint rate limit or concurrent MJPEG stream limit returns 429."""
    headers = _auth_headers()
    with TestClient(app) as client:
        # /api/analytics/predict/retrain is limited to 10/minute
        statuses = [
            client.post("/api/analytics/predict/retrain", headers=headers).status_code
            for _ in range(12)
        ]
        assert 429 in statuses

        # Concurrent MJPEG stream limit returns 429 when active count >= max_mjpeg_connections
        with patch("app.api.camera._active_mjpeg_streams", get_settings().max_mjpeg_connections):
            stream_resp = client.get("/api/camera/stream")
            assert stream_resp.status_code == 429


def test_websocket_message_size_and_invalid_json_protection() -> None:
    """WebSocket handles invalid JSON gracefully and closes oversized messages with 1009."""
    token = get_settings().api_token
    with TestClient(app) as client:
        with client.websocket_connect(f"/ws/telemetry?token={token}") as ws:
            _ = ws.receive_json()  # initial telemetry

            ws.send_text("{not-valid-json")
            err = ws.receive_json()
            assert err["type"] == "error"

            ws.send_text("x" * 2048)
            oversize_err = ws.receive_json()
            assert oversize_err["type"] == "error"
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_text()
            assert exc_info.value.code == 1009


def test_csv_formula_injection_escaping() -> None:
    """CSV export prefixes dangerous formula characters (=, +, -, @, tab, CR) with single quote."""
    from app.api.analytics import _sanitize_csv_cell

    for payload in ("=CMD()", "+1+1", "-2+3", "@SUM(A1:A2)", "\t=1", "\r=1", " =1+1"):
        sanitized = _sanitize_csv_cell(payload)
        assert sanitized.startswith("'")


def test_roi_json_path_traversal_blocked_and_atomic_write(tmp_path: Path) -> None:
    """ROIManager blocks '../' path traversal and writes JSON atomically."""
    manager = ROIManager()
    with pytest.raises(ValueError):
        manager.save_to_json("../outside.json", base_dir=tmp_path)
    with pytest.raises(ValueError):
        manager.load_from_json("../../etc/passwd", base_dir=tmp_path)

    saved = manager.save_to_json("roi_config.json", base_dir=tmp_path)
    assert saved.exists()
    loaded = manager.load_from_json("roi_config.json", base_dir=tmp_path)
    assert set(loaded.keys()) == {"P1", "P2", "P3", "P4"}


def test_log_masking_redacts_url_credentials_and_tokens() -> None:
    """Log formatter masks Bearer tokens, API keys, and embedded URL credentials."""
    raw = "Connecting to rtsp://admin:SuperSecret123@192.168.1.20:554/stream with Bearer my-secret-jwt"
    masked = mask_sensitive_text(raw)
    assert "SuperSecret123" not in masked
    assert "my-secret-jwt" not in masked
    assert "rtsp://***:***@192.168.1.20:554/stream" in masked
    assert "Bearer ***REDACTED***" in masked

    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="aipark.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=raw,
        args=(),
        exc_info=None,
    )
    formatted = formatter.format(record)
    assert "SuperSecret123" not in formatted
    assert "my-secret-jwt" not in formatted


def test_arduino_serial_parser_resilience_and_port_allowlist() -> None:
    """Serial parser safely ignores malformed/oversized lines and serial port selection enforces allowlist."""
    assert parse_telemetry_line("") is None
    assert parse_telemetry_line("not-json-garbage\x00\xff") is None
    assert parse_telemetry_line('{"dist_cm": "bad", "barrier": 123}') is None
    oversized = '{"dist_cm": 10.0, "barrier": "CLOSED", "pad": "' + ("A" * MAX_SERIAL_LINE_LENGTH) + '"}'
    assert parse_telemetry_line(oversized) is None

    valid = parse_telemetry_line('{"dist_cm": 12.5, "barrier": "OPEN", "gate_trigger": true}')
    assert valid == {"dist_cm": 12.5, "barrier": "OPEN", "gate_trigger": True}

    # Serial mode must reject ports not present in system list_serial_ports() allowlist
    with patch("app.services.orchestrator.list_serial_ports", return_value=[{"device": "COM4", "description": "Arduino", "hwid": "USB"}]):
        with TestClient(app) as client:
            resp = client.post(
                "/api/hardware/configure",
                headers=_auth_headers(),
                json={
                    "mode": "serial",
                    "port": "COM99",
                    "baudrate": 9600,
                    "ultrasonic_threshold_cm": 15.0,
                    "buzzer_enabled": True,
                },
            )
            assert resp.status_code == 422
