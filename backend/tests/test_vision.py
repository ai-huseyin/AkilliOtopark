"""Tests for ROI configuration manager, OpenCV occupancy detector, debounce, and overlay."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import time

import cv2
import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import PARKING_SLOTS
from app.core.database import Base
from app.services import repository
from app.services.camera.providers import DemoCameraProvider
from app.services.seed import seed_initial_data
from app.services.vision import (
    COLOR_FREE_BGR,
    COLOR_OCCUPIED_BGR,
    ParkingDetector,
    ROIManager,
    TemporalDebounceFilter,
    draw_scada_overlay,
    persist_occupancy_events,
)


def _make_synthetic_parking_frame(
    width: int,
    height: int,
    occupied_slots: set[str],
    roi_manager: ROIManager,
    *,
    flash_slot: str | None = None,
) -> np.ndarray:
    """Create a clean synthetic parking frame at any resolution for P1..P4."""
    frame = np.full((height, width, 3), (40, 44, 50), dtype=np.uint8)

    for code in PARKING_SLOTS:
        poly = roi_manager.to_pixel_polygon(code, width, height)
        x, y, w, h = cv2.boundingRect(poly)

        if code in occupied_slots:
            # Draw a realistic multi-part vehicle inside the ROI
            pad_x = max(4, w // 10)
            pad_y = max(4, h // 10)
            cx1, cy1 = x + pad_x, y + pad_y
            cx2, cy2 = x + w - pad_x, y + h - pad_y
            cv2.rectangle(frame, (cx1, cy1), (cx2, cy2), (175, 115, 55), -1)
            cv2.rectangle(frame, (cx1, cy1), (cx2, cy2), (235, 240, 245), 2)
            # Windshield / cabin
            win_x1 = cx1 + max(4, (cx2 - cx1) // 5)
            win_x2 = cx2 - max(4, (cx2 - cx1) // 5)
            win_y1 = cy1 + max(4, (cy2 - cy1) // 4)
            win_y2 = cy2 - max(4, (cy2 - cy1) // 4)
            cv2.rectangle(frame, (win_x1, win_y1), (win_x2, win_y2), (38, 46, 58), -1)
            # Headlights
            cv2.rectangle(frame, (cx1 + 4, cy1 + 2), (cx1 + 14, cy1 + 7), (210, 250, 255), -1)
            cv2.rectangle(frame, (cx2 - 14, cy1 + 2), (cx2 - 4, cy1 + 7), (210, 250, 255), -1)

        if flash_slot == code:
            # Simulate a momentary bright light reflection / pedestrian crossing
            cv2.line(frame, (x + 2, y + 2), (x + w - 2, y + h - 2), (245, 245, 245), 3)
            cv2.circle(frame, (x + w // 2, y + h // 2), max(6, w // 4), (240, 240, 240), -1)

    return frame


def _make_memory_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = SessionLocal()
    seed_initial_data(db)
    return db


def test_roi_manager_resolution_scaling_and_validation() -> None:
    manager = ROIManager()
    rois = manager.get_all_rois()
    assert tuple(rois.keys()) == PARKING_SLOTS

    poly_640 = manager.to_pixel_polygon("P1", 640, 360)
    poly_1280 = manager.to_pixel_polygon("P1", 1280, 720)
    assert poly_640.shape == (4, 2)
    assert poly_1280.shape == (4, 2)

    area_640 = cv2.contourArea(poly_640)
    area_1280 = cv2.contourArea(poly_1280)
    assert area_640 > 0
    # 1280x720 has 4x the area of 640x360
    assert pytest.approx(area_1280 / area_640, rel=0.05) == 4.0

    with pytest.raises(ValueError):
        manager.set_roi("P9", [(0.1, 0.1), (0.2, 0.1), (0.2, 0.2)])
    with pytest.raises(ValueError):
        manager.set_roi("P1", [(0.1, 0.1), (0.2, 0.2)])
    with pytest.raises(ValueError):
        manager.set_roi("P1", [(1.2, 0.1), (0.2, 0.1), (0.2, 0.2)])
    with pytest.raises(ValueError):
        manager.set_roi("P1", [(0.1, 0.1), (0.1, 0.1), (0.1, 0.5)])


def test_roi_manager_json_and_db_persistence(tmp_path: Path) -> None:
    manager = ROIManager()
    custom_p1 = [(0.05, 0.15), (0.22, 0.15), (0.22, 0.65), (0.05, 0.65)]
    initial_version = manager.version
    manager.set_roi("P1", custom_p1)
    assert manager.version == initial_version + 1

    json_path = tmp_path / "rois.json"
    manager.save_to_json(json_path)

    reloaded = ROIManager()
    reloaded.load_from_json(json_path)
    assert reloaded.get_roi("P1") == custom_p1

    db = _make_memory_session()
    try:
        updated_count = manager.save_to_db(db)
        assert updated_count == 4

        from_db = ROIManager()
        from_db.reset_defaults()
        from_db.load_from_db(db)
        assert from_db.get_roi("P1") == custom_p1
    finally:
        db.close()


@pytest.mark.parametrize("resolution", [(640, 360), (1280, 720)])
def test_detector_synthetic_occupied_and_empty_frames(resolution: tuple[int, int]) -> None:
    width, height = resolution
    roi_manager = ROIManager()
    detector = ParkingDetector(roi_manager, required_frames=3, occupancy_threshold=0.20)

    occupied_set = {"P1", "P3"}
    frame = _make_synthetic_parking_frame(width, height, occupied_set, roi_manager)

    for _ in range(3):
        result = detector.analyze_frame(frame)

    assert result.occupied_count == 2
    assert result.free_count == 2
    assert result.spots["P1"].is_occupied is True
    assert result.spots["P2"].is_occupied is False
    assert result.spots["P3"].is_occupied is True
    assert result.spots["P4"].is_occupied is False
    assert result.spots["P1"].score > result.spots["P2"].score


def test_detector_with_demo_camera_provider() -> None:
    provider = DemoCameraProvider(width=640, height=360)
    provider.connect()
    try:
        detector = ParkingDetector(required_frames=2, occupancy_threshold=0.18)
        frame = provider.read_frame()
        assert frame is not None

        detector.analyze_frame(frame)
        result = detector.analyze_frame(frame)

        # DemoCameraProvider starts with P1, P3, P4 occupied and P2 free
        assert result.spots["P1"].is_occupied is True
        assert result.spots["P2"].is_occupied is False
        assert result.spots["P3"].is_occupied is True
        assert result.spots["P4"].is_occupied is True
    finally:
        provider.release()


def test_temporal_debounce_ignores_single_frame_noise_and_emits_events() -> None:
    roi_manager = ROIManager()
    emitted: list[str] = []
    detector = ParkingDetector(
        roi_manager,
        required_frames=4,
        occupancy_threshold=0.20,
        on_state_change=lambda ev: emitted.append(f"{ev.spot_code}:{ev.event_type}"),
    )

    empty_frame = _make_synthetic_parking_frame(640, 360, set(), roi_manager)
    noisy_frame = _make_synthetic_parking_frame(640, 360, set(), roi_manager, flash_slot="P2")
    occupied_frame = _make_synthetic_parking_frame(640, 360, {"P2"}, roi_manager)

    # Establish baseline empty state
    res = detector.analyze_frame(empty_frame)
    assert res.spots["P2"].is_occupied is False

    # Single-frame flash on P2 must NOT change confirmed state
    res = detector.analyze_frame(noisy_frame)
    assert res.spots["P2"].is_occupied is False
    assert res.events == []

    # Back to empty resets pending counter
    res = detector.analyze_frame(empty_frame)
    assert res.spots["P2"].pending_frames == 0

    # 3 consecutive occupied frames still not enough (required_frames=4)
    t0 = datetime(2026, 12, 22, 1, 0, 0, tzinfo=timezone.utc)
    for i in range(3):
        res = detector.analyze_frame(occupied_frame, now_utc=t0 + timedelta(seconds=i))
        assert res.spots["P2"].is_occupied is False
        assert res.events == []

    # 4th consecutive occupied frame triggers ENTER event
    res = detector.analyze_frame(occupied_frame, now_utc=t0 + timedelta(seconds=4))
    assert res.spots["P2"].is_occupied is True
    assert len(res.events) == 1
    assert res.events[0].spot_code == "P2"
    assert res.events[0].event_type == "ENTER"
    assert res.events[0].occupied_count == 1
    assert emitted == ["P2:ENTER"]

    # 4 consecutive empty frames trigger EXIT with duration_seconds
    for i in range(4):
        res = detector.analyze_frame(empty_frame, now_utc=t0 + timedelta(seconds=10 + i))
    assert res.spots["P2"].is_occupied is False
    assert len(res.events) == 1
    assert res.events[0].event_type == "EXIT"
    assert res.events[0].duration_seconds == pytest.approx(9.0)


def test_temporal_debounce_time_window_and_db_persistence() -> None:
    filt = TemporalDebounceFilter(required_frames=2, min_duration_sec=1.5)
    raw_occ = {"P1": True, "P2": False, "P3": False, "P4": False}
    scores = {"P1": 0.7, "P2": 0.05, "P3": 0.05, "P4": 0.05}
    confs = {"P1": 0.85, "P2": 0.9, "P3": 0.9, "P4": 0.9}

    # Frame 1 at t=0.0
    _, events = filt.update(raw_occ, scores, confs, now_monotonic=0.0)
    assert events == []

    # Frame 2 at t=0.5 (< 1.5s min_duration_sec) -> still pending
    spots, events = filt.update(raw_occ, scores, confs, now_monotonic=0.5)
    assert events == []
    assert spots["P1"].is_occupied is False

    # Frame 3 at t=1.6 (>= 1.5s min_duration_sec) -> confirmed
    spots, events = filt.update(raw_occ, scores, confs, now_monotonic=1.6)
    assert len(events) == 1
    assert spots["P1"].is_occupied is True

    # Verify DB persistence helper
    db = _make_memory_session()
    try:
        roi_manager = ROIManager()
        detector = ParkingDetector(roi_manager, required_frames=1, occupancy_threshold=0.20)
        frame = _make_synthetic_parking_frame(640, 360, {"P1", "P4"}, roi_manager)
        analysis = detector.analyze_frame(frame)
        persisted = persist_occupancy_events(db, analysis, source="CAMERA")
        assert persisted == 2

        p1 = repository.get_parking_spot_by_code(db, "P1")
        p2 = repository.get_parking_spot_by_code(db, "P2")
        logs = repository.list_occupancy_logs(db)
        assert p1 is not None and p1.is_occupied is True
        assert p2 is not None and p2.is_occupied is False
        assert len(logs) == 2
    finally:
        db.close()


def test_detector_performance_under_25ms() -> None:
    roi_manager = ROIManager()
    detector = ParkingDetector(roi_manager, required_frames=3)
    frame = _make_synthetic_parking_frame(640, 360, {"P1", "P3"}, roi_manager)

    # Warm-up mask cache
    detector.analyze_frame(frame)

    timings: list[float] = []
    for _ in range(20):
        t0 = time.perf_counter()
        result = detector.analyze_frame(frame)
        timings.append((time.perf_counter() - t0) * 1000.0)
        assert result.processing_time_ms < 25.0

    avg_ms = sum(timings) / len(timings)
    assert avg_ms < 25.0


def test_scada_overlay_renderer_colors_and_immutability() -> None:
    roi_manager = ROIManager()
    detector = ParkingDetector(roi_manager, required_frames=1, occupancy_threshold=0.20)
    frame = _make_synthetic_parking_frame(640, 360, {"P1"}, roi_manager)
    original_copy = frame.copy()

    analysis = detector.analyze_frame(frame)
    rendered = draw_scada_overlay(frame, analysis, roi_manager, show_scores=True, copy=True)

    # Input frame must remain untouched
    assert np.array_equal(frame, original_copy)
    assert rendered.shape == frame.shape

    # Check that free (#10B981) and occupied (#EF4444) border colors appear in rendered output
    p1_poly = roi_manager.to_pixel_polygon("P1", 640, 360)
    p2_poly = roi_manager.to_pixel_polygon("P2", 640, 360)
    p1_top_mid = (int((p1_poly[0][0] + p1_poly[1][0]) // 2), int(p1_poly[0][1]))
    p2_top_mid = (int((p2_poly[0][0] + p2_poly[1][0]) // 2), int(p2_poly[0][1]))

    assert tuple(int(c) for c in rendered[p1_top_mid[1], p1_top_mid[0]]) == COLOR_OCCUPIED_BGR
    assert tuple(int(c) for c in rendered[p2_top_mid[1], p2_top_mid[0]]) == COLOR_FREE_BGR
