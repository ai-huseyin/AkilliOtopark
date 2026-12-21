"""Integration, security, rate-limit, and WebSocket tests for Faz 08."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import PARKING_SLOTS, get_settings
from app.core.database import SessionLocal
from app.core.rate_limit import limiter
from app.main import app
from app.schemas.parking import ParkingSpotUpdate
from app.schemas.system import NotificationCreate
from app.services import repository


def _auth_headers() -> dict[str, str]:
    token = get_settings().api_token
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _reset_rate_limiter_storage():
    """Ensure rate limiter counters do not leak across test cases."""
    limiter.reset()
    yield
    limiter.reset()


def test_dashboard_state_and_security_headers() -> None:
    """GET /api/dashboard/state returns full state and mandatory security headers."""
    with TestClient(app) as client:
        resp = client.get("/api/dashboard/state")

    assert resp.status_code == 200
    data = resp.json()
    assert data["total_capacity"] == 4
    assert len(data["spots"]) == 4
    assert data["occupied_count"] + data["free_count"] == 4
    assert data["barrier_state"] in {"OPEN", "CLOSED", "MOVING", "UNKNOWN"}
    assert "lcd_line1" in data and "lcd_line2" in data

    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Content-Security-Policy" in resp.headers


def test_protected_endpoints_reject_unauthorized_requests() -> None:
    """Protected write endpoints must return 401 when token is missing or invalid."""
    bad_headers = {"Authorization": "Bearer wrong-token-value"}
    with TestClient(app) as client:
        assert client.post("/api/barrier/control", json={"action": "open"}).status_code == 401
        assert client.post("/api/barrier/control", json={"action": "open"}, headers=bad_headers).status_code == 401
        assert client.post("/api/camera/source", json={"source_type": "demo", "source_url": ""}).status_code == 401
        assert client.post("/api/system/demo-mode", json={"enabled": True}).status_code == 401
        assert client.put("/api/settings", json={"settings": [{"key": "k1", "value": "v1", "value_type": "string"}]}).status_code == 401
        assert client.patch("/api/notifications/1/read", json={"is_read": True}).status_code == 401
        assert client.post("/api/notifications/read-all").status_code == 401


def test_websocket_rejects_unauthorized_and_streams_authenticated() -> None:
    """WS /ws/telemetry rejects invalid tokens and streams telemetry when authorized."""
    token = get_settings().api_token
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/ws/telemetry"):
                pass
        assert exc_info.value.code == 1008

        with pytest.raises(WebSocketDisconnect) as exc_info_bad:
            with client.websocket_connect("/ws/telemetry?token=invalid-token"):
                pass
        assert exc_info_bad.value.code == 1008

        with client.websocket_connect(f"/ws/telemetry?token={token}") as ws:
            packet = ws.receive_json()
            assert packet["type"] == "telemetry"
            assert packet["data"]["total_capacity"] == 4
            assert len(packet["data"]["spots"]) == 4

            ws.send_text("ping")
            pong = ws.receive_json()
            assert pong == {"type": "pong"}


def test_barrier_control_and_full_capacity_interlock() -> None:
    """Barrier opens when spots are free and returns 409 when all 4 spots are occupied."""
    headers = _auth_headers()
    with SessionLocal() as db:
        original_states = {s.code: s.is_occupied for s in repository.list_parking_spots(db)}
        for code in PARKING_SLOTS:
            repository.update_parking_spot(db, code, ParkingSpotUpdate(is_occupied=False))

    try:
        with TestClient(app) as client:
            open_resp = client.post(
                "/api/barrier/control",
                json={"action": "open"},
                headers=headers,
            )
            assert open_resp.status_code == 200
            assert open_resp.json()["barrier_state"] == "OPEN"

            close_resp = client.post(
                "/api/barrier/control",
                json={"action": "close"},
                headers=headers,
            )
            assert close_resp.status_code == 200
            assert close_resp.json()["barrier_state"] == "CLOSED"

            # Fill all 4 spots -> safety interlock must block opening
            with SessionLocal() as db:
                for code in PARKING_SLOTS:
                    repository.update_parking_spot(db, code, ParkingSpotUpdate(is_occupied=True))

            full_resp = client.post(
                "/api/barrier/control",
                json={"action": "open"},
                headers=headers,
            )
            assert full_resp.status_code == 409
    finally:
        with SessionLocal() as db:
            for code, was_occupied in original_states.items():
                repository.update_parking_spot(db, code, ParkingSpotUpdate(is_occupied=was_occupied))


def test_camera_source_ssrf_blocked_and_demo_allowed() -> None:
    """POST /api/camera/source blocks SSRF URLs with 422 and accepts demo."""
    headers = _auth_headers()
    with TestClient(app) as client:
        ssrf_resp = client.post(
            "/api/camera/source",
            json={
                "source_type": "ip_webcam",
                "source_url": "http://169.254.169.254/latest/meta-data/",
            },
            headers=headers,
        )
        assert ssrf_resp.status_code == 422

        demo_resp = client.post(
            "/api/camera/source",
            json={"source_type": "demo", "source_url": ""},
            headers=headers,
        )
        assert demo_resp.status_code == 200
        assert demo_resp.json()["source_type"] == "demo"


def test_demo_mode_settings_and_notifications_crud() -> None:
    """Test demo-mode toggle, settings bulk update, and notification read endpoints."""
    headers = _auth_headers()
    with SessionLocal() as db:
        notif = repository.create_notification(
            db,
            NotificationCreate(
                level="INFO",
                category="test",
                title="Test Notification",
                message="Faz 08 integration test",
            ),
        )
        notif_id = notif.id

    with TestClient(app) as client:
        demo_resp = client.post(
            "/api/system/demo-mode",
            json={"enabled": True},
            headers=headers,
        )
        assert demo_resp.status_code == 200
        assert demo_resp.json()["demo_mode"] is True

        put_settings = client.put(
            "/api/settings",
            json={
                "settings": [
                    {"key": "test_threshold", "value": "15", "value_type": "int"}
                ]
            },
            headers=headers,
        )
        assert put_settings.status_code == 200
        assert put_settings.json()["items"][0]["key"] == "test_threshold"

        get_settings_resp = client.get("/api/settings")
        assert get_settings_resp.status_code == 200
        assert any(item["key"] == "test_threshold" for item in get_settings_resp.json()["items"])

        patch_notif = client.patch(
            f"/api/notifications/{notif_id}/read",
            json={"is_read": True},
            headers=headers,
        )
        assert patch_notif.status_code == 200
        assert patch_notif.json()["is_read"] is True

        read_all_resp = client.post("/api/notifications/read-all", headers=headers)
        assert read_all_resp.status_code == 200
        assert "updated" in read_all_resp.json()

        list_notif = client.get("/api/notifications?unread_only=true")
        assert list_notif.status_code == 200
        assert list_notif.json()["unread_count"] == 0


def test_analytics_summary_and_export_formats() -> None:
    """GET /api/analytics/summary and /api/analytics/export return valid CSV and JSON."""
    with TestClient(app) as client:
        summary_resp = client.get("/api/analytics/summary")
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert len(summary["spots"]) == 4
        assert summary["current_occupied"] + summary["current_free"] == 4

        csv_resp = client.get("/api/analytics/export?format=csv")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "spot_code,event_type" in csv_resp.text

        json_resp = client.get("/api/analytics/export?format=json")
        assert json_resp.status_code == 200
        assert "application/json" in json_resp.headers["content-type"]
        parsed = json.loads(json_resp.text)
        assert isinstance(parsed, list)


def test_rate_limit_returns_429_when_exceeded() -> None:
    """Exceeding SlowAPI rate limit on /api/barrier/control (20/minute) returns 429."""
    headers = _auth_headers()
    with TestClient(app) as client:
        statuses = []
        for _ in range(22):
            resp = client.post(
                "/api/barrier/control",
                json={"action": "close"},
                headers=headers,
            )
            statuses.append(resp.status_code)

    assert 429 in statuses


def test_spot_manual_override_and_invalid_code() -> None:
    """POST /api/spots/{spot_code}/override updates occupancy and rejects invalid codes."""
    headers = _auth_headers()
    with TestClient(app) as client:
        ok_resp = client.post(
            "/api/spots/P1/override",
            json={"is_occupied": True},
            headers=headers,
        )
        assert ok_resp.status_code == 200
        body = ok_resp.json()
        assert body["spot"]["code"] == "P1"
        assert body["spot"]["is_occupied"] is True
        assert body["occupied_count"] >= 1

        bad_resp = client.post(
            "/api/spots/P9/override",
            json={"is_occupied": True},
            headers=headers,
        )
        assert bad_resp.status_code == 422

        # Restore P1 to free
        restore_resp = client.post(
            "/api/spots/P1/override",
            json={"is_occupied": False},
            headers=headers,
        )
        assert restore_resp.status_code == 200
        assert restore_resp.json()["spot"]["is_occupied"] is False
