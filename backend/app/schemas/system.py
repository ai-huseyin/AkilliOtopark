"""Pydantic schemas for system settings, notifications, and telemetry."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.base import StrictSchema

SettingValueType = Literal["string", "int", "float", "bool", "json"]
NotificationLevel = Literal["INFO", "WARNING", "CRITICAL"]
BarrierState = Literal["OPEN", "CLOSED", "MOVING", "UNKNOWN"]


class SystemSettingCreate(StrictSchema):
    """Input schema for creating or replacing a system setting."""

    key: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    value: str = Field(max_length=4096)
    value_type: SettingValueType = "string"


class SystemSettingUpdate(StrictSchema):
    """Input schema for updating a system setting value."""

    value: str = Field(max_length=4096)
    value_type: SettingValueType | None = None


class SystemSettingOut(StrictSchema):
    """Output schema for system settings."""

    key: str
    value: str
    value_type: SettingValueType
    updated_at: datetime


class NotificationCreate(StrictSchema):
    """Input schema for creating a system notification."""

    level: NotificationLevel = "INFO"
    category: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=2048)


class NotificationUpdate(StrictSchema):
    """Input schema for updating notification read state."""

    is_read: bool


class NotificationOut(StrictSchema):
    """Output schema for notification entries."""

    id: int
    level: NotificationLevel
    category: str
    title: str
    message: str
    is_read: bool
    created_at: datetime


class TelemetrySnapshotCreate(StrictSchema):
    """Input schema for storing a periodic telemetry snapshot."""

    occupied_count: int = Field(ge=0, le=4)
    free_count: int = Field(ge=0, le=4)
    barrier_state: BarrierState
    ultrasonic_cm: float | None = Field(default=None, ge=0.0, le=1000.0)
    fps: float = Field(default=0.0, ge=0.0, le=120.0)


class TelemetrySnapshotOut(StrictSchema):
    """Output schema for telemetry snapshot records."""

    id: int
    occupied_count: int
    free_count: int
    barrier_state: BarrierState
    ultrasonic_cm: float | None
    fps: float
    created_at: datetime
