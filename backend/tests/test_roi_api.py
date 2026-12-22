"""Tests for ROI calibration endpoints, Pydantic validation, and camera snapshot."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.services import repository
from app.services.vision.roi_manager import DEFAULT_ROI_POLYGONS


def _auth_headers() -> dict[str, str]:
    token = get_settings().api_token
    return {"Authorization": f"Bearer {token}"}


def _valid_rois_payload() -> dict[str, object]:
    return {
        "rois": {
            "P1": [[0.05, 0.20], [0.24, 0.20], [0.24, 0.62], [0.05, 0.62]],
            "P2": [[0.29, 0.20], [0.48, 0.20], [0.48, 0.62], [0.29, 0.62]],
            "P3": [[0.52, 0.20], [0.71, 0.20], [0.71, 0.62], [0.52, 0.62]],
            "P4": [[0.75, 0.20], [0.94, 0.20], [0.94, 0.62], [0.75, 0.62]],
        }
    }


def test_get_roi_returns_polygons_and_resolution() -> None:
    """GET /api/roi returns normalized P1..P4 polygons and active frame resolution."""
    with TestClient(app) as client:
        response = client.get("/api/roi")

    assert response.status_code == 200
    data = response.json()
    assert set(data["rois"].keys()) == {"P1", "P2", "P3", "P4"}
    assert data["resolution"]["width"] > 0
    assert data["resolution"]["height"] > 0
    assert data["version"] >= 1


def test_put_roi_persists_to_db_and_updates_detector_immediately() -> None:
    """PUT /api/roi validates, saves to DB, and updates detector without stream restart."""
    payload = _valid_rois_payload()

    with TestClient(app) as client:
        initial_stream_running = app.state.stream_manager.is_running
        initial_version = app.state.roi_manager.version

        put_resp = client.put("/api/roi", json=payload, headers=_auth_headers())
        assert put_resp.status_code == 200
        data = put_resp.json()

        assert data["version"] == initial_version + 1
        assert app.state.detector.roi_manager.version == data["version"]
        assert app.state.stream_manager.is_running == initial_stream_running
        assert data["rois"]["P1"] == [[0.05, 0.2], [0.24, 0.2], [0.24, 0.62], [0.05, 0.62]]

        with SessionLocal() as db:
            spot = repository.get_parking_spot_by_code(db, "P1")
            assert spot is not None
            assert json.loads(spot.roi_polygon_json) == [
                [0.05, 0.2],
                [0.24, 0.2],
                [0.24, 0.62],
                [0.05, 0.62],
            ]

        # Reset back to defaults so shared DB stays clean
        reset_resp = client.post("/api/roi/reset", headers=_auth_headers())
        assert reset_resp.status_code == 200
        reset_data = reset_resp.json()
        assert reset_data["rois"]["P1"] == [list(pt) for pt in DEFAULT_ROI_POLYGONS["P1"]]


def test_put_roi_rejects_invalid_coordinates_with_422() -> None:
    """Out-of-range (< 0 or > 1), missing vertices, > 8 vertices, and missing spots return 422."""
    headers = _auth_headers()
    with TestClient(app) as client:
        # Coordinate > 1.0
        bad_gt_one = _valid_rois_payload()
        bad_gt_one["rois"]["P1"][0] = [1.05, 0.2]  # type: ignore[index]
        assert client.put("/api/roi", json=bad_gt_one, headers=headers).status_code == 422

        # Coordinate < 0.0
        bad_lt_zero = _valid_rois_payload()
        bad_lt_zero["rois"]["P2"][1] = [0.3, -0.01]  # type: ignore[index]
        assert client.put("/api/roi", json=bad_lt_zero, headers=headers).status_code == 422

        # Fewer than 3 vertices
        too_few_pts = _valid_rois_payload()
        too_few_pts["rois"]["P3"] = [[0.5, 0.2], [0.7, 0.2]]  # type: ignore[index]
        assert client.put("/api/roi", json=too_few_pts, headers=headers).status_code == 422

        # More than 8 vertices
        too_many_pts = _valid_rois_payload()
        too_many_pts["rois"]["P4"] = [[0.1 * i, 0.1] for i in range(9)]  # type: ignore[index]
        assert client.put("/api/roi", json=too_many_pts, headers=headers).status_code == 422

        # Missing spot P4
        missing_spot = _valid_rois_payload()
        del missing_spot["rois"]["P4"]  # type: ignore[attr-defined]
        assert client.put("/api/roi", json=missing_spot, headers=headers).status_code == 422

        # Extra unknown field forbidden by StrictSchema
        extra_field = _valid_rois_payload()
        extra_field["unexpected"] = True
        assert client.put("/api/roi", json=extra_field, headers=headers).status_code == 422


def test_camera_snapshot_returns_valid_jpeg() -> None:
    """GET /api/camera/snapshot returns a JPEG image with no-store cache header."""
    with TestClient(app) as client:
        response = client.get("/api/camera/snapshot")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert "no-store" in response.headers.get("cache-control", "")
    # JPEG SOI marker (0xFF 0xD8)
    assert response.content[:2] == b"\xff\xd8"
