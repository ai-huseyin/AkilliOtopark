"""Export all ORM models for metadata registration and clean imports."""

from app.models.parking import OccupancyLog, ParkingSpot
from app.models.system import Notification, SystemSetting, TelemetrySnapshot

__all__ = [
    "Notification",
    "OccupancyLog",
    "ParkingSpot",
    "SystemSetting",
    "TelemetrySnapshot",
]
