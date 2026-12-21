"""Export all Pydantic schemas."""

from app.schemas.base import StrictSchema
from app.schemas.ml import (
    ConfidenceIntervalOut,
    DensityLevel,
    HorizonPredictionOut,
    ModelMode,
    PredictionResponse,
    RetrainResponse,
)
from app.schemas.parking import (
    OccupancyLogCreate,
    OccupancyLogOut,
    ParkingSpotCreate,
    ParkingSpotOut,
    ParkingSpotUpdate,
)
from app.schemas.system import (
    NotificationCreate,
    NotificationOut,
    NotificationUpdate,
    SystemSettingCreate,
    SystemSettingOut,
    SystemSettingUpdate,
    TelemetrySnapshotCreate,
    TelemetrySnapshotOut,
)

__all__ = [
    "NotificationCreate",
    "NotificationOut",
    "NotificationUpdate",
    "OccupancyLogCreate",
    "OccupancyLogOut",
    "ParkingSpotCreate",
    "ParkingSpotOut",
    "ParkingSpotUpdate",
    "StrictSchema",
    "SystemSettingCreate",
    "SystemSettingOut",
    "SystemSettingUpdate",
    "TelemetrySnapshotCreate",
    "TelemetrySnapshotOut",
]
