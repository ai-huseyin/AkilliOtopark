"""Integration tests for Faz 13 settings validation, camera validation, and hardware config."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.main import app


def _auth_headers() -> dict[str, str]:
    token = get_settings().api_token
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _reset_rate_limiter_storage():
    limiter.reset()
    yield
    limiter.reset()


def test_hardware_ports_and_configure_flow() -> None:
    """GET /api/hardware/ports lists ports and POST /api/hardware/configure updates runtime."""
    with TestClient(app) as client:
        ports_resp = client.get("/api/hardware/ports")
        assert ports_resp.status_code == 200
        ports_data = ports_resp.json()
        assert isinstance(ports_data["ports"], list)
        assert ports_data["mode"] in {"simulated", "serial"}
        assert ports_data["current_baudrate"] >= 1200

        # Unauthorized configure rejected
        unauth = client.post(
            "/api/hardware/configure",
            json={
                "mode": "simulated",
                "port": "SIMULATED",
                "baudrate": 9600,
                "ultrasonic_threshold_cm": 15.0,
                "buzzer_enabled": True,
            },
        )
        assert unauth.status_code == 401

        # Invalid baudrate rejected
        bad_baud = client.post(
            "/api/hardware/configure",
            headers=_auth_headers(),
            json={
                "mode": "simulated",
                "port": "SIMULATED",
                "baudrate": 12345,
                "ultrasonic_threshold_cm": 15.0,
                "buzzer_enabled": True,
            },
        )
        assert bad_baud.status_code == 422

        # Serial mode without port rejected
        empty_port = client.post(
            "/api/hardware/configure",
            headers=_auth_headers(),
            json={
                "mode": "serial",
                "port": "   ",
                "baudrate": 9600,
                "ultrasonic_threshold_cm": 15.0,
                "buzzer_enabled": True,
            },
        )
        assert empty_port.status_code == 422

        # Valid simulated reconfiguration persists and updates orchestrator
        ok_resp = client.post(
            "/api/hardware/configure",
            headers=_auth_headers(),
            json={
                "mode": "simulated",
                "port": "SIMULATED",
                "baudrate": 115200,
                "ultrasonic_threshold_cm": 22.5,
                "buzzer_enabled": False,
            },
        )
        assert ok_resp.status_code == 200
        ok_data = ok_resp.json()
        assert ok_data["mode"] == "simulated"
        assert ok_data["baudrate"] == 115200
        assert ok_data["ultrasonic_threshold_cm"] == pytest.approx(22.5)
        assert ok_data["buzzer_enabled"] is False

        # Verify persisted in /api/settings
        settings_resp = client.get("/api/settings")
        assert settings_resp.status_code == 200
        settings_map = {item["key"]: item["value"] for item in settings_resp.json()["items"]}
        assert settings_map["arduino_baudrate"] == "115200"
        assert settings_map["ultrasonic_threshold_cm"] == "22.5"
        assert settings_map["buzzer_enabled"] == "false"


def test_camera_validate_ssrf_and_valid_sources() -> None:
    """POST /api/camera/validate blocks SSRF targets and accepts safe sources."""
    with TestClient(app) as client:
        ssrf_resp = client.post(
            "/api/camera/validate",
            headers=_auth_headers(),
            json={
                "source_type": "ip_webcam",
                "source_url": "http://169.254.169.254/latest/meta-data",
            },
        )
        assert ssrf_resp.status_code == 422
        assert "SSRF" in ssrf_resp.json()["detail"]

        bad_scheme = client.post(
            "/api/camera/validate",
            headers=_auth_headers(),
            json={
                "source_type": "ip_webcam",
                "source_url": "file:///etc/passwd",
            },
        )
        assert bad_scheme.status_code == 422

        bad_usb = client.post(
            "/api/camera/validate",
            headers=_auth_headers(),
            json={
                "source_type": "usb",
                "source_url": "99",
            },
        )
        assert bad_usb.status_code == 422

        valid_ip = client.post(
            "/api/camera/validate",
            headers=_auth_headers(),
            json={
                "source_type": "ip_webcam",
                "source_url": "http://192.168.1.42:8080/video",
            },
        )
        assert valid_ip.status_code == 200
        assert valid_ip.json()["valid"] is True

        valid_usb = client.post(
            "/api/camera/validate",
            headers=_auth_headers(),
            json={"source_type": "usb", "source_url": "1"},
        )
        assert valid_usb.status_code == 200
        assert valid_usb.json()["normalized_target"] == "1"


def test_settings_validation_and_dynamic_vision_reconfiguration() -> None:
    """PUT /api/settings validates ranges, persists to DB, and updates detector."""
    with TestClient(app) as client:
        invalid_threshold = client.put(
            "/api/settings",
            headers=_auth_headers(),
            json={
                "settings": [
                    {
                        "key": "occupancy_threshold",
                        "value": "1.75",
                        "value_type": "float",
                    }
                ]
            },
        )
        assert invalid_threshold.status_code == 422

        invalid_density = client.put(
            "/api/settings",
            headers=_auth_headers(),
            json={
                "settings": [
                    {
                        "key": "ui_density",
                        "value": "ultra-wide",
                        "value_type": "string",
                    }
                ]
            },
        )
        assert invalid_density.status_code == 422

        valid_resp = client.put(
            "/api/settings",
            headers=_auth_headers(),
            json={
                "settings": [
                    {
                        "key": "occupancy_threshold",
                        "value": "0.31",
                        "value_type": "float",
                    },
                    {
                        "key": "debounce_frames",
                        "value": "7",
                        "value_type": "int",
                    },
                    {
                        "key": "camera_analysis_fps",
                        "value": "18",
                        "value_type": "int",
                    },
                    {
                        "key": "ui_density",
                        "value": "compact",
                        "value_type": "string",
                    },
                ]
            },
        )
        assert valid_resp.status_code == 200

        # Verify live detector and orchestrator updated
        assert app.state.detector.occupancy_threshold == pytest.approx(0.31)
        assert app.state.detector.debouncer.required_frames == 7
        assert app.state.orchestrator._analysis_fps == 18

        # Verify persisted in DB
        get_resp = client.get("/api/settings")
        assert get_resp.status_code == 200
        settings_map = {item["key"]: item["value"] for item in get_resp.json()["items"]}
        assert settings_map["occupancy_threshold"] == "0.31"
        assert settings_map["debounce_frames"] == "7"
        assert settings_map["camera_analysis_fps"] == "18"
        assert settings_map["ui_density"] == "compact"
