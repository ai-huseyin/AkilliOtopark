"""Analytics and ML occupancy prediction API endpoints."""

from __future__ import annotations

import logging
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.ml.predictor import OccupancyPredictor
from app.schemas.ml import PredictionResponse, RetrainResponse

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
