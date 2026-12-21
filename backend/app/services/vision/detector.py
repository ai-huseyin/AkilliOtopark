"""OpenCV parking occupancy detector, temporal debounce filter, and SCADA overlay."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import threading
import time
from typing import Callable, Literal

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import PARKING_SLOTS
from app.schemas.parking import OccupancyLogCreate, OccupancySource, ParkingSpotUpdate
from app.services import repository
from app.services.vision.roi_manager import ROIManager

logger = logging.getLogger("aipark.vision.detector")

# SCADA overlay colors in OpenCV BGR format
COLOR_FREE_BGR: tuple[int, int, int] = (129, 185, 16)       # #10B981
COLOR_OCCUPIED_BGR: tuple[int, int, int] = (68, 68, 239)   # #EF4444
COLOR_BADGE_BG_BGR: tuple[int, int, int] = (20, 24, 28)
COLOR_TEXT_BGR: tuple[int, int, int] = (240, 245, 250)


@dataclass(frozen=True, slots=True)
class SpotDetectionResult:
    """Detection state for a single parking spot on a single frame."""

    spot_code: str
    is_occupied: bool
    raw_occupied: bool
    score: float
    confidence: float
    pending_frames: int


@dataclass(frozen=True, slots=True)
class OccupancyChangeEvent:
    """Event emitted when a spot transitions after passing temporal debounce."""

    spot_code: str
    previous_occupied: bool
    is_occupied: bool
    event_type: Literal["ENTER", "EXIT"]
    confidence: float
    score: float
    occupied_count: int
    duration_seconds: float | None
    timestamp: datetime


@dataclass(frozen=True, slots=True)
class FrameAnalysisResult:
    """Aggregated analysis output for one camera frame."""

    spots: dict[str, SpotDetectionResult]
    events: list[OccupancyChangeEvent]
    occupied_count: int
    free_count: int
    processing_time_ms: float
    frame_width: int
    frame_height: int


@dataclass(slots=True)
class _SpotFilterState:
    confirmed_occupied: bool = False
    pending_occupied: bool | None = None
    consecutive_count: int = 0
    pending_since_mono: float | None = None
    occupied_since_utc: datetime | None = None


@dataclass(frozen=True, slots=True)
class _CachedROIMask:
    x: int
    y: int
    w: int
    h: int
    mask_crop: np.ndarray
    pixel_area: int
    polygon: np.ndarray


class TemporalDebounceFilter:
    """Consecutive-frame + optional time-window debounce filter for P1..P4."""

    def __init__(
        self,
        *,
        required_frames: int = 5,
        min_duration_sec: float = 0.0,
    ) -> None:
        if required_frames < 1:
            raise ValueError("required_frames must be >= 1.")
        if min_duration_sec < 0.0:
            raise ValueError("min_duration_sec must be >= 0.0.")

        self.required_frames = required_frames
        self.min_duration_sec = min_duration_sec
        self._lock = threading.Lock()
        self._states: dict[str, _SpotFilterState] = {
            code: _SpotFilterState() for code in PARKING_SLOTS
        }

    def set_initial_state(self, spot_code: str, is_occupied: bool) -> None:
        """Initialize confirmed state for a spot without emitting an event."""
        if spot_code not in self._states:
            raise ValueError(f"Unknown spot_code: {spot_code}")
        with self._lock:
            now_utc = datetime.now(timezone.utc) if is_occupied else None
            self._states[spot_code] = _SpotFilterState(
                confirmed_occupied=is_occupied,
                occupied_since_utc=now_utc,
            )

    def reset(self) -> None:
        """Reset all spots to free with empty debounce counters."""
        with self._lock:
            self._states = {code: _SpotFilterState() for code in PARKING_SLOTS}

    def update(
        self,
        raw_states: dict[str, bool],
        scores: dict[str, float],
        confidences: dict[str, float],
        *,
        now_monotonic: float | None = None,
        now_utc: datetime | None = None,
    ) -> tuple[dict[str, SpotDetectionResult], list[OccupancyChangeEvent]]:
        """Update filter with raw frame decisions and emit confirmed transitions."""
        mono = time.monotonic() if now_monotonic is None else now_monotonic
        utc = datetime.now(timezone.utc) if now_utc is None else now_utc

        with self._lock:
            transitions: list[tuple[str, bool, bool, float | None]] = []

            for code in PARKING_SLOTS:
                state = self._states[code]
                raw_occ = bool(raw_states.get(code, False))

                if raw_occ == state.confirmed_occupied:
                    state.pending_occupied = None
                    state.consecutive_count = 0
                    state.pending_since_mono = None
                    continue

                if state.pending_occupied != raw_occ:
                    state.pending_occupied = raw_occ
                    state.consecutive_count = 1
                    state.pending_since_mono = mono
                else:
                    state.consecutive_count += 1

                elapsed = (
                    mono - state.pending_since_mono
                    if state.pending_since_mono is not None
                    else 0.0
                )
                if (
                    state.consecutive_count >= self.required_frames
                    and elapsed >= self.min_duration_sec
                ):
                    prev_occ = state.confirmed_occupied
                    duration_sec: float | None = None
                    if prev_occ and not raw_occ and state.occupied_since_utc is not None:
                        duration_sec = max(
                            0.0, (utc - state.occupied_since_utc).total_seconds()
                        )

                    state.confirmed_occupied = raw_occ
                    state.pending_occupied = None
                    state.consecutive_count = 0
                    state.pending_since_mono = None
                    state.occupied_since_utc = utc if raw_occ else None
                    transitions.append((code, prev_occ, raw_occ, duration_sec))

            occupied_count = sum(
                1 for code in PARKING_SLOTS if self._states[code].confirmed_occupied
            )

            results: dict[str, SpotDetectionResult] = {}
            for code in PARKING_SLOTS:
                state = self._states[code]
                results[code] = SpotDetectionResult(
                    spot_code=code,
                    is_occupied=state.confirmed_occupied,
                    raw_occupied=bool(raw_states.get(code, False)),
                    score=scores.get(code, 0.0),
                    confidence=confidences.get(code, 0.0),
                    pending_frames=state.consecutive_count,
                )

            events: list[OccupancyChangeEvent] = []
            for code, prev_occ, new_occ, duration_sec in transitions:
                events.append(
                    OccupancyChangeEvent(
                        spot_code=code,
                        previous_occupied=prev_occ,
                        is_occupied=new_occ,
                        event_type="ENTER" if new_occ else "EXIT",
                        confidence=confidences.get(code, 0.0),
                        score=scores.get(code, 0.0),
                        occupied_count=occupied_count,
                        duration_seconds=duration_sec,
                        timestamp=utc,
                    )
                )

            return results, events


class ParkingDetector:
    """OpenCV-based real-time parking occupancy detector with ROI masking & debounce."""

    def __init__(
        self,
        roi_manager: ROIManager | None = None,
        *,
        occupancy_threshold: float = 0.22,
        hysteresis_delta: float = 0.04,
        required_frames: int = 5,
        min_duration_sec: float = 0.0,
        max_analysis_width: int = 640,
        on_state_change: Callable[[OccupancyChangeEvent], None] | None = None,
    ) -> None:
        if not (0.0 < occupancy_threshold < 1.0):
            raise ValueError("occupancy_threshold must be between 0.0 and 1.0.")
        if not (0.0 <= hysteresis_delta < occupancy_threshold):
            raise ValueError(
                "hysteresis_delta must be >= 0.0 and strictly less than occupancy_threshold."
            )
        if max_analysis_width < 64:
            raise ValueError("max_analysis_width must be >= 64.")

        self.roi_manager = roi_manager or ROIManager()
        self.occupancy_threshold = occupancy_threshold
        self.hysteresis_delta = hysteresis_delta
        self.max_analysis_width = max_analysis_width
        self.on_state_change = on_state_change
        self.debouncer = TemporalDebounceFilter(
            required_frames=required_frames,
            min_duration_sec=min_duration_sec,
        )

        self._morph_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        self._cache_lock = threading.Lock()
        self._cached_key: tuple[int, int, int] | None = None
        self._cached_masks: dict[str, _CachedROIMask] = {}

    def _get_masks(self, width: int, height: int) -> dict[str, _CachedROIMask]:
        """Return cached ROI masks for (width, height, roi_version), rebuilding if needed."""
        roi_version = self.roi_manager.version
        key = (width, height, roi_version)

        with self._cache_lock:
            if self._cached_key == key and self._cached_masks:
                return self._cached_masks

            masks: dict[str, _CachedROIMask] = {}
            for code in PARKING_SLOTS:
                poly = self.roi_manager.to_pixel_polygon(code, width, height)
                x, y, w, h = cv2.boundingRect(poly)
                w = max(1, w)
                h = max(1, h)
                local_poly = poly - np.array([x, y], dtype=np.int32)
                mask_crop = np.zeros((h, w), dtype=np.uint8)
                cv2.fillPoly(mask_crop, [local_poly], 255)
                pixel_area = max(1, int(cv2.countNonZero(mask_crop)))
                masks[code] = _CachedROIMask(
                    x=x,
                    y=y,
                    w=w,
                    h=h,
                    mask_crop=mask_crop,
                    pixel_area=pixel_area,
                    polygon=poly,
                )

            self._cached_key = key
            self._cached_masks = masks
            return masks

    def _extract_feature_map(self, frame: np.ndarray) -> np.ndarray:
        """Run grayscale + GaussianBlur + adaptiveThreshold + Canny + morphology."""
        if frame.ndim == 2:
            gray = frame
        else:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        adaptive = cv2.adaptiveThreshold(
            blurred,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV,
            25,
            16,
        )
        edges = cv2.Canny(blurred, 50, 150)
        combined = cv2.bitwise_or(adaptive, edges)
        return cv2.morphologyEx(combined, cv2.MORPH_CLOSE, self._morph_kernel, iterations=1)

    def _score_to_confidence(self, score: float, is_occupied: bool) -> float:
        """Convert raw density score into [0.0, 1.0] decision confidence."""
        if is_occupied:
            span = max(1e-6, 1.0 - self.occupancy_threshold)
            norm = 0.5 + 0.5 * ((score - self.occupancy_threshold) / span)
        else:
            span = max(1e-6, self.occupancy_threshold)
            norm = 0.5 + 0.5 * ((self.occupancy_threshold - score) / span)
        return round(min(1.0, max(0.0, norm)), 4)

    def analyze_frame(
        self,
        frame: np.ndarray,
        *,
        now_monotonic: float | None = None,
        now_utc: datetime | None = None,
    ) -> FrameAnalysisResult:
        """Analyze a BGR/grayscale frame and return debounced P1..P4 occupancy states."""
        if frame is None or frame.size == 0:
            raise ValueError("Input frame must be a non-empty numpy array.")

        start_ns = time.perf_counter_ns()
        height, width = frame.shape[:2]

        if width > self.max_analysis_width:
            scale = self.max_analysis_width / float(width)
            proc_w = self.max_analysis_width
            proc_h = max(1, int(round(height * scale)))
            proc_frame = cv2.resize(frame, (proc_w, proc_h), interpolation=cv2.INTER_AREA)
        else:
            proc_w, proc_h = width, height
            proc_frame = frame

        masks = self._get_masks(proc_w, proc_h)
        feature_map = self._extract_feature_map(proc_frame)

        scores: dict[str, float] = {}
        raw_states: dict[str, bool] = {}
        confidences: dict[str, float] = {}

        # Read previous confirmed states for hysteresis comparison
        with self.debouncer._lock:
            prev_confirmed = {
                code: self.debouncer._states[code].confirmed_occupied
                for code in PARKING_SLOTS
            }

        for code in PARKING_SLOTS:
            roi = masks[code]
            roi_patch = feature_map[roi.y : roi.y + roi.h, roi.x : roi.x + roi.w]
            masked = cv2.bitwise_and(roi_patch, roi.mask_crop)
            active_pixels = cv2.countNonZero(masked)
            score = min(1.0, max(0.0, active_pixels / float(roi.pixel_area)))
            scores[code] = round(score, 4)

            threshold = (
                self.occupancy_threshold - self.hysteresis_delta
                if prev_confirmed[code]
                else self.occupancy_threshold
            )
            raw_occ = score >= threshold
            raw_states[code] = raw_occ
            confidences[code] = self._score_to_confidence(score, raw_occ)

        spots, events = self.debouncer.update(
            raw_states,
            scores,
            confidences,
            now_monotonic=now_monotonic,
            now_utc=now_utc,
        )

        if events and self.on_state_change is not None:
            for event in events:
                try:
                    self.on_state_change(event)
                except Exception:
                    logger.exception(
                        "on_state_change callback failed",
                        extra={"spot_code": event.spot_code, "event_type": event.event_type},
                    )

        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        occupied_count = sum(1 for spot in spots.values() if spot.is_occupied)

        return FrameAnalysisResult(
            spots=spots,
            events=events,
            occupied_count=occupied_count,
            free_count=len(PARKING_SLOTS) - occupied_count,
            processing_time_ms=round(elapsed_ms, 3),
            frame_width=width,
            frame_height=height,
        )


def persist_occupancy_events(
    db: Session,
    analysis: FrameAnalysisResult,
    *,
    source: OccupancySource = "CAMERA",
) -> int:
    """Persist confirmed occupancy state changes and audit logs to SQLite."""
    if not analysis.events:
        return 0

    persisted = 0
    for event in analysis.events:
        repository.update_parking_spot(
            db,
            event.spot_code,
            ParkingSpotUpdate(
                is_occupied=event.is_occupied,
                confidence=event.confidence,
            ),
        )
        repository.create_occupancy_log(
            db,
            OccupancyLogCreate(
                spot_code=event.spot_code,
                event_type=event.event_type,
                occupied_count=event.occupied_count,
                duration_seconds=event.duration_seconds,
                source=source,
            ),
        )
        persisted += 1

    return persisted


def draw_scada_overlay(
    frame: np.ndarray,
    analysis: FrameAnalysisResult,
    roi_manager: ROIManager,
    *,
    show_scores: bool = True,
    fill_alpha: float = 0.14,
    copy: bool = True,
) -> np.ndarray:
    """Draw SCADA-style ROI frames (#10B981 free / #EF4444 occupied) and P1..P4 badges."""
    output = frame.copy() if copy else frame
    height, width = output.shape[:2]

    for code in PARKING_SLOTS:
        spot = analysis.spots.get(code)
        if spot is None:
            continue

        poly = roi_manager.to_pixel_polygon(code, width, height)
        color = COLOR_OCCUPIED_BGR if spot.is_occupied else COLOR_FREE_BGR

        if fill_alpha > 0.0:
            x, y, w, h = cv2.boundingRect(poly)
            if w > 0 and h > 0:
                patch = output[y : y + h, x : x + w]
                overlay_patch = patch.copy()
                local_poly = poly - np.array([x, y], dtype=np.int32)
                cv2.fillPoly(overlay_patch, [local_poly], color)
                cv2.addWeighted(
                    overlay_patch,
                    fill_alpha,
                    patch,
                    1.0 - fill_alpha,
                    0.0,
                    dst=patch,
                )

        cv2.polylines(output, [poly], isClosed=True, color=color, thickness=2, lineType=cv2.LINE_AA)

        label = f"{code} {spot.confidence:.2f}" if show_scores else code
        anchor_x = int(np.min(poly[:, 0]))
        anchor_y = int(np.min(poly[:, 1]))

        (text_w, text_h), baseline = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1
        )
        pad_x = 5
        pad_y = 4
        box_x1 = max(0, anchor_x)
        box_y1 = max(0, anchor_y)
        box_x2 = min(width - 1, box_x1 + text_w + pad_x * 2)
        box_y2 = min(height - 1, box_y1 + text_h + baseline + pad_y * 2)

        cv2.rectangle(output, (box_x1, box_y1), (box_x2, box_y2), COLOR_BADGE_BG_BGR, -1)
        cv2.rectangle(output, (box_x1, box_y1), (box_x2, box_y2), color, 1)
        cv2.putText(
            output,
            label,
            (box_x1 + pad_x, box_y1 + text_h + pad_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            COLOR_TEXT_BGR,
            1,
            cv2.LINE_AA,
        )

    return output
