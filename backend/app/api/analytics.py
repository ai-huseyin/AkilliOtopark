"""Analytics, summary/export, and ML occupancy prediction API endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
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
from app.core.security import require_api_token
from app.ml.predictor import OccupancyPredictor
from app.schemas.api import (
    AnalyticsSummaryOut,
    AnalyticsTrendsOut,
    SpotSummaryOut,
    TrendPointOut,
)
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
    _token: str = Depends(require_api_token),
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


_DANGEROUS_CSV_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def _sanitize_csv_cell(value: object) -> str:
    """Prevent CSV formula injection in exported spreadsheets."""
    text = "" if value is None else str(value)
    if text.startswith(_DANGEROUS_CSV_PREFIXES) or text.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{text}"
    return text


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """Ensure datetime is timezone-aware in UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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
                enter_events=sum(1 for log in spot_logs if log.event_type == "ENTER"),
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


def _downsample_indices(total: int, max_points: int = 48) -> list[int]:
    """Select evenly spaced indices while preserving first and last items."""
    if total <= max_points:
        return list(range(total))
    step = (total - 1) / float(max_points - 1)
    indices = [round(i * step) for i in range(max_points)]
    indices[0] = 0
    indices[-1] = total - 1
    return sorted(set(indices))


@router.get("/trends", response_model=AnalyticsTrendsOut)
@limiter.limit("120/minute")
async def get_analytics_trends(
    request: Request,
    range: Literal["1h", "today", "7d"] = Query(default="1h"),
    db: Session = Depends(get_db),
) -> AnalyticsTrendsOut:
    """Return time-series occupancy trend points for 1h, today, or 7d."""
    _ = request
    now = datetime.now(timezone.utc)
    if range == "1h":
        start_at = now - timedelta(hours=1)
        label_fmt = "%H:%M"
    elif range == "today":
        start_at = now.replace(hour=0, minute=0, second=0, microsecond=0)
        label_fmt = "%H:%M"
    else:
        start_at = now - timedelta(days=7)
        label_fmt = "%d.%m %H:%M"

    snapshots = list(
        reversed(
            repository.list_telemetry_snapshots(
                db, start_at=start_at, end_at=now, limit=2000
            )
        )
    )
    total_capacity = max(1, len(PARKING_SLOTS))
    points: list[TrendPointOut] = []

    if snapshots:
        indices = _downsample_indices(len(snapshots), max_points=48)
        for idx in indices:
            snap = snapshots[idx]
            ts = _ensure_utc(snap.created_at) or now
            occ = max(0, min(total_capacity, int(snap.occupied_count)))
            free = max(0, total_capacity - occ)
            rate = round((occ / float(total_capacity)) * 100.0, 1)
            points.append(
                TrendPointOut(
                    timestamp=ts.isoformat(),
                    label=ts.strftime(label_fmt),
                    occupied_count=occ,
                    free_count=free,
                    occupancy_rate=rate,
                )
            )
        return AnalyticsTrendsOut(
            range=range,
            points=points,
            total_snapshots=len(snapshots),
            has_data=True,
        )

    logs = list(
        reversed(
            repository.list_occupancy_logs(
                db, start_at=start_at, end_at=now, limit=500
            )
        )
    )
    if logs:
        indices = _downsample_indices(len(logs), max_points=48)
        for idx in indices:
            log = logs[idx]
            ts = _ensure_utc(log.created_at) or now
            occ = max(0, min(total_capacity, int(log.occupied_count)))
            free = max(0, total_capacity - occ)
            rate = round((occ / float(total_capacity)) * 100.0, 1)
            points.append(
                TrendPointOut(
                    timestamp=ts.isoformat(),
                    label=ts.strftime(label_fmt),
                    occupied_count=occ,
                    free_count=free,
                    occupancy_rate=rate,
                )
            )
        return AnalyticsTrendsOut(
            range=range,
            points=points,
            total_snapshots=len(logs),
            has_data=True,
        )

    return AnalyticsTrendsOut(
        range=range,
        points=[],
        total_snapshots=0,
        has_data=False,
    )


def _build_export_response(
    records: list[dict[str, object]],
    columns: list[str],
    filename_stem: str,
    fmt: Literal["csv", "json"],
) -> Response:
    """Serialize export records into sanitized CSV or JSON response."""
    if fmt == "json":
        return Response(
            content=json.dumps(records, indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{filename_stem}.json"',
                "Cache-Control": "no-store",
            },
        )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in records:
        writer.writerow([_sanitize_csv_cell(row.get(col)) for col in columns])

    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename_stem}.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/export")
@limiter.limit("30/minute")
async def export_analytics(
    request: Request,
    format: Literal["csv", "json"] = Query(default="csv"),
    dataset: Literal["logs", "snapshots"] = Query(default="logs"),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=5000),
    db: Session = Depends(get_db),
) -> Response:
    """Export occupancy logs or telemetry snapshots in CSV or JSON format."""
    _ = request
    start_utc = _ensure_utc(start_date)
    end_utc = _ensure_utc(end_date)
    if start_utc is not None and end_utc is not None and start_utc > end_utc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date cannot be after end_date",
        )

    if dataset == "snapshots":
        snapshots = repository.list_telemetry_snapshots(
            db, start_at=start_utc, end_at=end_utc, limit=limit
        )
        records: list[dict[str, object]] = [
            {
                "id": snap.id,
                "occupied_count": snap.occupied_count,
                "free_count": snap.free_count,
                "barrier_state": snap.barrier_state,
                "ultrasonic_cm": snap.ultrasonic_cm,
                "fps": snap.fps,
                "created_at": snap.created_at.isoformat(),
            }
            for snap in snapshots
        ]
        columns = [
            "id",
            "occupied_count",
            "free_count",
            "barrier_state",
            "ultrasonic_cm",
            "fps",
            "created_at",
        ]
        return _build_export_response(records, columns, "aipark-snapshots", format)

    logs = repository.list_occupancy_logs(
        db, start_at=start_utc, end_at=end_utc, limit=limit
    )
    records = [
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
    columns = [
        "id",
        "spot_code",
        "event_type",
        "occupied_count",
        "duration_seconds",
        "source",
        "created_at",
    ]
    return _build_export_response(records, columns, "aipark-analytics", format)
