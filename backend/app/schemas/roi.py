"""Pydantic v2 schemas for ROI calibration API endpoints."""

from __future__ import annotations

import math
from typing import Annotated

from pydantic import Field, field_validator

from app.core.config import PARKING_SLOTS
from app.schemas.base import StrictSchema
from app.schemas.parking import SpotCode
from app.services.vision.roi_manager import validate_normalized_polygon

NormalizedPoint = tuple[float, float]
NormalizedPolygon = Annotated[list[NormalizedPoint], Field(min_length=3, max_length=8)]


class FrameResolutionOut(StrictSchema):
    """Active camera frame dimensions in pixels."""

    width: int = Field(ge=1)
    height: int = Field(ge=1)


class ROIStateResponse(StrictSchema):
    """Current normalized ROI polygons (P1..P4) and frame resolution."""

    rois: dict[SpotCode, NormalizedPolygon]
    resolution: FrameResolutionOut
    version: int = Field(ge=1)


class ROIUpdateRequest(StrictSchema):
    """Validated payload for updating all 4 parking slot ROI polygons."""

    rois: dict[SpotCode, NormalizedPolygon]

    @field_validator("rois")
    @classmethod
    def validate_all_spots_and_polygons(
        cls,
        value: dict[SpotCode, NormalizedPolygon],
    ) -> dict[SpotCode, list[NormalizedPoint]]:
        """Ensure all P1..P4 slots are present with valid [0.0, 1.0] polygons."""
        expected = set(PARKING_SLOTS)
        provided = set(value.keys())
        if provided != expected:
            missing = sorted(expected - provided)
            raise ValueError(
                f"All parking spots {list(PARKING_SLOTS)} are required; missing: {missing}."
            )

        validated: dict[SpotCode, list[NormalizedPoint]] = {}
        for code in PARKING_SLOTS:
            raw_poly = value[code]
            if not (3 <= len(raw_poly) <= 8):
                raise ValueError(
                    f"Spot {code} polygon must have between 3 and 8 vertices, got {len(raw_poly)}."
                )
            for x, y in raw_poly:
                if not (math.isfinite(x) and math.isfinite(y)):
                    raise ValueError(f"Spot {code} contains non-finite coordinates.")
                if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                    raise ValueError(
                        f"Spot {code} coordinates must be within [0.0, 1.0], got ({x}, {y})."
                    )
            validated[code] = validate_normalized_polygon(raw_poly)  # type: ignore[index]

        return validated
