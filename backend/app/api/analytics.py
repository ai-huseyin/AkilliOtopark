"""Analytics, summary/export, and ML occupancy prediction API endpoints."""

from __future__ import annotations

import csv
import io
import json
import logging
from typing import Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import PARKING_SLOTS
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.ml.predictor import OccupancyPredictor
from app.schemas.api import AnalyticsSummaryOut, SpotSummaryOut
from app.schemas.ml import PredictionResponse, RetrainResponse
from app.services import repository

logger = logging.getLogger("aipark.api.analytics")

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _get_predictor(request: Request) -> OccupancyPredictor:
    predictor = getattr(request.app.state, "predictor", None)
    if predictor is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML predictor is not initialized",
        )
    return cast(OccupancyPredictor, predictor)


@router.get("/predict", response_model=PredictionResponse)
@limiter.limit("60/minute")
async def predict_occupancy(
    request: Request,
    db: Session = Depends(get_db),
) -> PredictionResponse:
    """Return +1h and +2h parking occupancy predictions with confidence intervals."""
    predictor = _get_predictor(request)
    return predictor.predict(db=db, use_cache=True)


@router.post("/predict/retrain", response_model=RetrainResponse)
@limiter.limit("10/minute")
async def retrain_predictor(
    request: Request,
    db: Session = Depends(get_db),
) -> RetrainResponse:
    """Manually trigger ML model retraining from database history."""
    predictor = _get_predictor(request)
    result = predictor.retrain(db=db)
    logger.info(
        "ML occupancy predictor retrained",
        extra={
            "model_mode": result.model_mode,
            "sample_count": result.sample_count,
            "train_mae": result.train_mae,
        },
    )
    return result


def _sanitize_csv_cell(value: object) -> str:
    """Prevent CSV formula injection in exported spreadsheets."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{text}"
    return text


@router.get("/summary", response_model=AnalyticsSummaryOut)
@limiter.limit("120/minute")
async def get_analytics_summary(
    request: Request,
    db: Session = Depends(get_db),
) -> AnalyticsSummaryOut:
    """Return aggregated occupancy statistics and per-spot summary."""
    _ = request
    spots = repository.list_parking_spots(db)
    logs = repository.list_occupancy_logs(db, limit=500)
    snapshots = repository.list_telemetry_snapshots(db, limit=500)

    total_capacity = max(1, len(spots) or len(PARKING_SLOTS))
    current_occupied = sum(1 for s in spots if s.is_occupied)
    current_free = max(0, total_capacity - current_occupied)
    occupancy_rate = round((current_occupied / float(total_capacity)) * 100.0, 1)

    enter_events = sum(1 for log in logs if log.event_type == "ENTER")
    exit_events = sum(1 for log in logs if log.event_type == "EXIT")
    durations = [float(log.duration_seconds) for log in logs if log.duration_seconds is not None]
    avg_duration = round(sum(durations) / len(durations), 2) if durations else None

    spot_map = {s.code: s for s in spots}
    spot_summaries: list[SpotSummaryOut] = []
    for code in PARKING_SLOTS:
        spot_logs = [log for log in logs if log.spot_code == code]
        spot_durations = [
            float(log.duration_seconds)
            for log in spot_logs
            if log.duration_seconds is not None
        ]
        spot_avg = (
            round(sum(spot_durations) / len(spot_durations), 2)
            if spot_durations
            else None
        )
        spot_obj = spot_map.get(code)
        spot_summaries.append(
            SpotSummaryOut(
                spot_code=code,
                is_occupied=bool(spot_obj.is_occupied) if spot_obj else False,
                total_events=len(spot_logs),
                avg_duration_seconds=spot_avg,
            )
        )

    return AnalyticsSummaryOut(
        total_events=len(logs),
        enter_events=enter_events,
        exit_events=exit_events,
        avg_duration_seconds=avg_duration,
        current_occupied=current_occupied,
        current_free=current_free,
        occupancy_rate=occupancy_rate,
        snapshot_count=len(snapshots),
        spots=spot_summaries,
    )


@router.get("/export")
@limiter.limit("30/minute")
async def export_analytics(
    request: Request,
    format: Literal["csv", "json"] = Query(default="csv"),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> Response:
    """Export occupancy logs in CSV or JSON format."""
    _ = request
    logs = repository.list_occupancy_logs(db, limit=limit)

    if format == "json":
        payload = [
            {
                "id": log.id,
                "spot_code": log.spot_code,
                "event_type": log.event_type,
                "occupied_count": log.occupied_count,
                "duration_seconds": log.duration_seconds,
                "source": log.source,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ]
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="aipark-analytics.json"',
                "Cache-Control": "no-store",
            },
        )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["id", "spot_code", "event_type", "occupied_count", "duration_seconds", "source", "created_at"]
    )
    for log in logs:
        writer.writerow(
            [
                _sanitize_csv_cell(log.id),
                _sanitize_csv_cell(log.spot_code),
                _sanitize_csv_cell(log.event_type),
                _sanitize_csv_cell(log.occupied_count),
                _sanitize_csv_cell(log.duration_seconds),
                _sanitize_csv_cell(log.source),
                _sanitize_csv_cell(log.created_at.isoformat()),
            ]
        )

    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="aipark-analytics.csv"',
            "Cache-Control": "no-store",
        },
    )
