"""Normalized ROI polygon configuration manager for parking spots P1..P4."""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
import threading
from typing import Iterable, Sequence

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import PARKING_SLOTS
from app.schemas.parking import ParkingSpotUpdate
from app.services import repository

logger = logging.getLogger("aipark.vision.roi")

Point2D = tuple[float, float]
Polygon2D = list[Point2D]

# Default normalized (0.0 - 1.0) rectangular ROIs for P1..P4 aligned with the 4-bay layout.
DEFAULT_ROI_POLYGONS: dict[str, Polygon2D] = {
    "P1": [(0.0531, 0.1944), (0.2406, 0.1944), (0.2406, 0.6167), (0.0531, 0.6167)],
    "P2": [(0.2875, 0.1944), (0.4750, 0.1944), (0.4750, 0.6167), (0.2875, 0.6167)],
    "P3": [(0.5219, 0.1944), (0.7094, 0.1944), (0.7094, 0.6167), (0.5219, 0.6167)],
    "P4": [(0.7563, 0.1944), (0.9438, 0.1944), (0.9438, 0.6167), (0.7563, 0.6167)],
}


def _polygon_area(points: Sequence[Point2D]) -> float:
    """Compute polygon area via the shoelace formula."""
    n = len(points)
    area = 0.0
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def validate_spot_code(code: str) -> str:
    """Validate that a spot code is one of the configured parking slots (P1..P4)."""
    normalized = code.strip().upper()
    if normalized not in PARKING_SLOTS:
        raise ValueError(
            f"Invalid parking spot code '{code}'. Expected one of {PARKING_SLOTS}."
        )
    return normalized


def validate_normalized_polygon(polygon: Iterable[Sequence[float]]) -> Polygon2D:
    """Validate and normalize a polygon of (x, y) points in [0.0, 1.0]."""
    points: Polygon2D = []
    for raw_pt in polygon:
        if len(raw_pt) != 2:
            raise ValueError(f"Each polygon vertex must have 2 coordinates, got {raw_pt!r}.")
        x = float(raw_pt[0])
        y = float(raw_pt[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"Polygon coordinates must be finite numbers, got ({x}, {y}).")
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValueError(
                f"Normalized coordinates must be within [0.0, 1.0], got ({x}, {y})."
            )
        points.append((round(x, 6), round(y, 6)))

    if len(points) < 3:
        raise ValueError(f"Polygon must contain at least 3 vertices, got {len(points)}.")

    if _polygon_area(points) < 1e-6:
        raise ValueError("Polygon area is too small or degenerate.")

    return points


class ROIManager:
    """Thread-safe manager for normalized parking slot ROIs and persistence."""

    def __init__(
        self,
        initial_rois: dict[str, Iterable[Sequence[float]]] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._version = 1
        self._rois: dict[str, Polygon2D] = {
            code: list(DEFAULT_ROI_POLYGONS[code]) for code in PARKING_SLOTS
        }
        if initial_rois is not None:
            self.update_from_dict(initial_rois)

    @property
    def version(self) -> int:
        """Monotonic version counter incremented whenever any ROI changes."""
        with self._lock:
            return self._version

    def get_roi(self, code: str) -> Polygon2D:
        """Return a copy of the normalized polygon for a parking spot."""
        spot_code = validate_spot_code(code)
        with self._lock:
            return list(self._rois[spot_code])

    def get_all_rois(self) -> dict[str, Polygon2D]:
        """Return copies of all normalized ROI polygons ordered P1..P4."""
        with self._lock:
            return {code: list(self._rois[code]) for code in PARKING_SLOTS}

    def set_roi(self, code: str, polygon: Iterable[Sequence[float]]) -> Polygon2D:
        """Validate and update the normalized ROI polygon for a single spot."""
        spot_code = validate_spot_code(code)
        validated = validate_normalized_polygon(polygon)
        with self._lock:
            self._rois[spot_code] = validated
            self._version += 1
            return list(validated)

    def reset_defaults(self) -> dict[str, Polygon2D]:
        """Reset all ROIs back to the default 4-slot template."""
        with self._lock:
            self._rois = {
                code: list(DEFAULT_ROI_POLYGONS[code]) for code in PARKING_SLOTS
            }
            self._version += 1
            return self.get_all_rois()

    def update_from_dict(
        self,
        mapping: dict[str, Iterable[Sequence[float]]],
    ) -> dict[str, Polygon2D]:
        """Validate and apply multiple ROI polygons atomically."""
        validated_updates: dict[str, Polygon2D] = {}
        for code, polygon in mapping.items():
            spot_code = validate_spot_code(code)
            validated_updates[spot_code] = validate_normalized_polygon(polygon)

        with self._lock:
            self._rois.update(validated_updates)
            self._version += 1
            return self.get_all_rois()

    def to_pixel_polygon(self, code: str, width: int, height: int) -> np.ndarray:
        """Map a normalized ROI polygon to integer pixel coordinates for (width, height)."""
        if width <= 0 or height <= 0:
            raise ValueError(f"Frame dimensions must be positive, got {width}x{height}.")

        points = self.get_roi(code)
        pixel_pts = [
            [
                min(width - 1, max(0, int(round(x * (width - 1))))),
                min(height - 1, max(0, int(round(y * (height - 1))))),
            ]
            for x, y in points
        ]
        return np.array(pixel_pts, dtype=np.int32)

    def to_pixel_polygons(self, width: int, height: int) -> dict[str, np.ndarray]:
        """Map all P1..P4 normalized ROIs to pixel coordinate arrays."""
        return {
            code: self.to_pixel_polygon(code, width, height)
            for code in PARKING_SLOTS
        }

    def save_to_json(self, file_path: str | Path) -> Path:
        """Persist current ROIs to a JSON file."""
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self.get_all_rois()
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        logger.info("Saved ROI configuration to JSON", extra={"path": str(path)})
        return path

    def load_from_json(self, file_path: str | Path) -> dict[str, Polygon2D]:
        """Load and validate ROIs from a JSON file."""
        path = Path(file_path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("ROI JSON file must contain an object mapping spot codes to polygons.")
        loaded = self.update_from_dict(raw)
        logger.info("Loaded ROI configuration from JSON", extra={"path": str(path)})
        return loaded

    def save_to_db(self, db: Session) -> int:
        """Persist all P1..P4 ROI polygons into the parking_spots table."""
        rois = self.get_all_rois()
        updated_count = 0
        for code in PARKING_SLOTS:
            payload = ParkingSpotUpdate(roi_polygon_json=json.dumps(rois[code]))
            spot = repository.update_parking_spot(db, code, payload)
            if spot is not None:
                updated_count += 1
        logger.info("Saved ROI configuration to database", extra={"updated_spots": updated_count})
        return updated_count

    def load_from_db(self, db: Session) -> dict[str, Polygon2D]:
        """Load ROI polygons from database, keeping defaults for empty/unset entries."""
        spots = repository.list_parking_spots(db)
        updates: dict[str, Polygon2D] = {}
        for spot in spots:
            if spot.code not in PARKING_SLOTS:
                continue
            raw_json = (spot.roi_polygon_json or "").strip()
            if not raw_json or raw_json == "[]":
                continue
            try:
                parsed = json.loads(raw_json)
                if isinstance(parsed, list) and len(parsed) >= 3:
                    updates[spot.code] = validate_normalized_polygon(parsed)
            except (json.JSONDecodeError, ValueError) as exc:
                logger.warning(
                    "Ignoring invalid DB ROI polygon; keeping current ROI",
                    extra={"spot_code": spot.code, "error": str(exc)},
                )

        if updates:
            return self.update_from_dict(updates)
        return self.get_all_rois()
