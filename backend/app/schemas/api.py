"""Pydantic schemas for Faz 08 REST API and WebSocket telemetry."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.base import StrictSchema
from app.schemas.parking import ParkingSpotOut
from app.schemas.system import (
    BarrierState,
    NotificationOut,
    SystemSettingCreate,
    SystemSettingOut,
)


class DashboardStateOut(StrictSchema):
    """Real-time dashboard state combining vision, hardware, and system status."""

    spots: list[ParkingSpotOut]
    occupied_count: int = Field(ge=0, le=4)
    free_count: int = Field(ge=0, le=4)
    total_capacity: int = Field(ge=1, le=4)
    occupancy_rate: float = Field(ge=0.0, le=100.0)
    barrier_state: BarrierState
    ultrasonic_cm: float | None = Field(default=None, ge=0.0, le=1000.0)
    gate_trigger: bool
    hardware_mode: Literal["serial", "simulated"]
    hardware_connected: bool
    lcd_line1: str
    lcd_line2: str
    led_green: bool
    led_red: bool
    fps: float = Field(ge=0.0)
    camera_source_type: str
    camera_connected: bool
    demo_mode: bool
    unread_notifications: int = Field(default=0, ge=0)
    timestamp: str


class BarrierControlRequest(StrictSchema):
    """Manual or automatic barrier command payload."""

    action: Literal["open", "close", "auto"]


class BarrierControlResponse(StrictSchema):
    """Result of a barrier control command."""

    accepted: bool
    action: Literal["open", "close", "auto"]
    barrier_state: BarrierState
    free_count: int = Field(ge=0, le=4)
    message: str


class DemoModeRequest(StrictSchema):
    """Toggle one-click Demo Mode."""

    enabled: bool


class DemoModeResponse(StrictSchema):
    """Response after toggling Demo Mode."""

    demo_mode: bool
    camera_source_type: str
    hardware_mode: Literal["serial", "simulated"]
    message: str


class CameraSourceRequest(StrictSchema):
    """Validated camera source switch request."""

    source_type: Literal["ip_webcam", "rtsp", "usb", "demo"]
    source_url: str = Field(default="", max_length=512)


class CameraSourceResponse(StrictSchema):
    """Camera source switch confirmation."""

    source_type: str
    connected: bool
    resolution: str
    target_fps: int


class NotificationListOut(StrictSchema):
    """Paginated notification list with unread count."""

    items: list[NotificationOut]
    unread_count: int = Field(ge=0)
    total: int = Field(ge=0)


class MarkAllReadResponse(StrictSchema):
    """Count of notifications marked as read."""

    updated: int = Field(ge=0)


class SettingsListOut(StrictSchema):
    """List of persisted system settings."""

    items: list[SystemSettingOut]


class SettingsBulkUpdateRequest(StrictSchema):
    """Bulk upsert request for system settings."""

    settings: list[SystemSettingCreate] = Field(min_length=1, max_length=50)


class SpotSummaryOut(StrictSchema):
    """Per-spot analytics summary."""

    spot_code: str
    is_occupied: bool
    total_events: int = Field(ge=0)
    enter_events: int = Field(default=0, ge=0)
    avg_duration_seconds: float | None = Field(default=None, ge=0.0)


class SpotOverrideRequest(StrictSchema):
    """Manual operator override payload for a parking spot."""

    is_occupied: bool


class SpotOverrideResponse(StrictSchema):
    """Result of a manual parking spot override."""

    spot: ParkingSpotOut
    free_count: int = Field(ge=0, le=4)
    occupied_count: int = Field(ge=0, le=4)
    message: str


class AnalyticsSummaryOut(StrictSchema):
    """Aggregated parking analytics summary."""

    total_events: int = Field(ge=0)
    enter_events: int = Field(ge=0)
    exit_events: int = Field(ge=0)
    avg_duration_seconds: float | None = Field(default=None, ge=0.0)
    current_occupied: int = Field(ge=0, le=4)
    current_free: int = Field(ge=0, le=4)
    occupancy_rate: float = Field(ge=0.0, le=100.0)
    snapshot_count: int = Field(ge=0)
    spots: list[SpotSummaryOut]


class TrendPointOut(StrictSchema):
    """Single time-series point for occupancy trend chart."""

    timestamp: str
    label: str
    occupied_count: int = Field(ge=0, le=4)
    free_count: int = Field(ge=0, le=4)
    occupancy_rate: float = Field(ge=0.0, le=100.0)


class AnalyticsTrendsOut(StrictSchema):
    """Time-series occupancy trend response for 1h / today / 7d ranges."""

    range: Literal["1h", "today", "7d"]
    points: list[TrendPointOut]
    total_snapshots: int = Field(ge=0)
    has_data: bool


class CameraValidateResponse(StrictSchema):
    """Validation result for a candidate camera source without switching."""

    valid: bool
    source_type: str
    normalized_target: str
    message: str


class SerialPortOut(StrictSchema):
    """Single serial port descriptor."""

    device: str
    description: str
    hwid: str


class HardwarePortsOut(StrictSchema):
    """Available serial ports and active hardware configuration."""

    ports: list[SerialPortOut]
    current_port: str | None
    current_baudrate: int = Field(ge=1200, le=115200)
    mode: Literal["serial", "simulated"]
    connected: bool
    ultrasonic_threshold_cm: float = Field(ge=2.0, le=400.0)
    buzzer_enabled: bool


class HardwareConfigureRequest(StrictSchema):
    """Runtime hardware reconfiguration request."""

    mode: Literal["serial", "simulated"]
    port: str = Field(default="COM3", max_length=64)
    baudrate: int = Field(default=9600, ge=1200, le=115200)
    ultrasonic_threshold_cm: float = Field(default=15.0, ge=2.0, le=400.0)
    buzzer_enabled: bool = True


class HardwareConfigureResponse(StrictSchema):
    """Runtime hardware reconfiguration result."""

    mode: Literal["serial", "simulated"]
    connected: bool
    port: str | None
    baudrate: int = Field(ge=1200, le=115200)
    ultrasonic_threshold_cm: float = Field(ge=2.0, le=400.0)
    buzzer_enabled: bool
    message: str
