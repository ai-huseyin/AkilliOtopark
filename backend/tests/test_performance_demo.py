"""Performance, memory stability, and Demo Mode end-to-end verification tests."""

from __future__ import annotations

import time
import tracemalloc

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.services.camera.providers import DemoCameraProvider
from app.services.vision.detector import ParkingDetector
from app.services.vision.roi_manager import ROIManager


def test_demo_vision_pipeline_throughput_and_memory() -> None:
    """Ensure 120 synthetic Demo frames process quickly without unbounded memory growth."""
    roi_manager = ROIManager()
    detector = ParkingDetector(roi_manager=roi_manager, required_frames=4)
    provider = DemoCameraProvider(width=640, height=360)
    assert provider.connect() is True

    # Warm-up 5 frames
    for _ in range(5):
        frame = provider.read_frame()
        assert frame is not None
        detector.analyze_frame(frame)

    tracemalloc.start()
    snap_before = tracemalloc.take_snapshot()
    start = time.perf_counter()

    for _ in range(120):
        frame = provider.read_frame()
        assert frame is not None
        result = detector.analyze_frame(frame)
        assert len(result.spots) == 4

    elapsed = time.perf_counter() - start
    snap_after = tracemalloc.take_snapshot()
    tracemalloc.stop()
    provider.release()

    avg_ms = (elapsed / 120.0) * 1000.0
    diff_bytes = sum(stat.size_diff for stat in snap_after.compare_to(snap_before, "lineno"))

    # Must easily sustain >= 15 FPS (< 66 ms/frame) and keep net memory growth < 2 MB
    assert avg_ms < 66.0, f"CV pipeline too slow: {avg_ms:.2f} ms/frame"
    assert diff_bytes < 2 * 1024 * 1024, f"Unexpected memory growth: {diff_bytes} bytes"


def test_api_latency_and_demo_mode_end_to_end() -> None:
    """Verify health/dashboard/WS latency and 1-click Demo Mode across all 4 tabs."""
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.api_token}"}

    with TestClient(app) as client:
        t0 = time.perf_counter()
        health = client.get("/api/health")
        health_ms = (time.perf_counter() - t0) * 1000.0
        assert health.status_code == 200
        assert health_ms < 250.0

        # Toggle Demo Mode ON
        demo_on = client.post(
            "/api/system/demo-mode",
            headers=headers,
            json={"enabled": True},
        )
        assert demo_on.status_code == 200
        assert demo_on.json()["demo_mode"] is True

        # Dashboard, Analytics, Notifications, Settings all respond cleanly
        t1 = time.perf_counter()
        dash = client.get("/api/dashboard/state", headers=headers)
        dash_ms = (time.perf_counter() - t1) * 1000.0
        assert dash.status_code == 200
        assert dash_ms < 500.0
        dash_json = dash.json()
        assert dash_json["total_capacity"] == 4
        assert len(dash_json["spots"]) == 4

        analytics = client.get("/api/analytics/summary", headers=headers)
        assert analytics.status_code == 200

        notifications = client.get("/api/notifications", headers=headers)
        assert notifications.status_code == 200

        settings_res = client.get("/api/settings", headers=headers)
        assert settings_res.status_code == 200

        # WebSocket telemetry receives initial packet promptly
        t_ws = time.perf_counter()
        with client.websocket_connect(f"/ws/telemetry?token={settings.api_token}") as ws:
            packet = ws.receive_json()
            ws_ms = (time.perf_counter() - t_ws) * 1000.0
            assert packet["type"] == "telemetry"
            assert ws_ms < 1000.0
