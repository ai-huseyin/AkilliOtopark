"""Pydantic schemas for parking spots and occupancy logs."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.base import StrictSchema

SpotCode = Literal["P1", "P2", "P3", "P4"]
OccupancyEventType = Literal["ENTER", "EXIT", "MANUAL_OVERRIDE"]
OccupancySource = Literal["CAMERA", "SENSOR", "DEMO"]


class ParkingSpotCreate(StrictSchema):
    """Input schema for creating a parking spot."""

    code: SpotCode
    name: str = Field(min_length=1, max_length=64)
    is_occupied: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    roi_polygon_json: str = Field(default="[]", min_length=2)


class ParkingSpotUpdate(StrictSchema):
    """Input schema for updating a parking spot state or ROI."""

    name: str | None = Field(default=None, min_length=1, max_length=64)
    is_occupied: bool | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    roi_polygon_json: str | None = Field(default=None, min_length=2)


class ParkingSpotOut(StrictSchema):
    """Output schema for parking spot responses."""

    id: int
    code: SpotCode
    name: str
    is_occupied: bool
    confidence: float
    roi_polygon_json: str
    last_changed_at: datetime | None
    updated_at: datetime


class OccupancyLogCreate(StrictSchema):
    """Input schema for recording an occupancy event."""

    spot_code: SpotCode
    event_type: OccupancyEventType
    occupied_count: int = Field(ge=0, le=4)
    duration_seconds: float | None = Field(default=None, ge=0.0)
    source: OccupancySource


class OccupancyLogOut(StrictSchema):
    """Output schema for occupancy log entries."""

    id: int
    spot_code: SpotCode
    event_type: OccupancyEventType
    occupied_count: int
    duration_seconds: float | None
    source: OccupancySource
    created_at: datetime
