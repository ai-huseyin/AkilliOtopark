"""Pydantic schemas for ML occupancy forecasting and retraining."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.base import StrictSchema

DensityLevel = Literal["DÜŞÜK", "ORTA", "YÜKSEK"]
ModelMode = Literal["cold_start", "trained"]


class ConfidenceIntervalOut(StrictSchema):
    """Lower and upper prediction bounds in both vehicle count and percentage."""

    low_count: float = Field(ge=0.0, le=4.0)
    high_count: float = Field(ge=0.0, le=4.0)
    low_percent: float = Field(ge=0.0, le=100.0)
    high_percent: float = Field(ge=0.0, le=100.0)


class HorizonPredictionOut(StrictSchema):
    """Forecast for a single future horizon (+1h or +2h)."""

    horizon_hours: int = Field(ge=1, le=2)
    target_timestamp: datetime
    predicted_occupied_count: int = Field(ge=0, le=4)
    predicted_occupied_float: float = Field(ge=0.0, le=4.0)
    occupancy_percent: float = Field(ge=0.0, le=100.0)
    confidence_interval: ConfidenceIntervalOut
    density_level: DensityLevel


class PredictionResponse(StrictSchema):
    """Response payload for 1-2 hour parking occupancy forecast."""

    generated_at: datetime
    model_mode: ModelMode
    sample_count: int = Field(ge=0)
    cached: bool
    inference_ms: float = Field(ge=0.0)
    predictions: list[HorizonPredictionOut] = Field(min_length=2, max_length=2)


class RetrainResponse(StrictSchema):
    """Response payload after manual ML model retraining."""

    status: Literal["ok"] = "ok"
    model_mode: ModelMode
    sample_count: int = Field(ge=0)
    retrained_at: datetime
    train_mae: float = Field(ge=0.0)
