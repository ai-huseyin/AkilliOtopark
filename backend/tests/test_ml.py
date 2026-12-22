"""Unit and API tests for ML occupancy feature engineering, predictor, and endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import time

from fastapi.testclient import TestClient
import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
from app.main import app
from app.ml.features import (
    FEATURE_NAMES,
    OccupancySample,
    build_feature_vector,
    compute_lag_features,
    compute_time_features,
)
from app.ml.predictor import OccupancyPredictor, classify_density
from app.models.system import TelemetrySnapshot
from app.schemas.ml import PredictionResponse, RetrainResponse


def _create_memory_session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return session_factory()


def test_compute_time_features_cyclic_and_weekend() -> None:
    """Cyclic encodings stay in [-1, 1] and weekend flag reflects weekday."""
    weekday_dt = datetime(2026, 3, 18, 9, 30, tzinfo=timezone.utc)  # Wednesday
    weekend_dt = datetime(2026, 3, 21, 14, 0, tzinfo=timezone.utc)  # Saturday

    weekday_feats = compute_time_features(weekday_dt)
    weekend_feats = compute_time_features(weekend_dt)

    assert weekday_feats["is_weekend"] == 0.0
    assert weekend_feats["is_weekend"] == 1.0
    for key in ("hour_sin", "hour_cos", "dow_sin", "dow_cos"):
        assert -1.0 <= weekday_feats[key] <= 1.0
        assert -1.0 <= weekend_feats[key] <= 1.0


def test_compute_lag_features_averages_and_trend_slope() -> None:
    """Lag features accurately compute rolling means and upward/downward trend slope."""
    ref = datetime(2026, 3, 18, 12, 0, tzinfo=timezone.utc)
    rising_samples = [
        OccupancySample(timestamp=ref - timedelta(minutes=50), occupied_count=0),
        OccupancySample(timestamp=ref - timedelta(minutes=25), occupied_count=2),
        OccupancySample(timestamp=ref - timedelta(minutes=10), occupied_count=4),
    ]
    feats = compute_lag_features(rising_samples, ref, capacity=4)
    assert feats["current_occupancy_ratio"] == 1.0
    assert feats["avg_15m"] == 1.0
    assert feats["avg_30m"] == 0.75
    assert round(feats["avg_60m"], 2) == 0.5
    assert feats["trend_slope"] > 0.0

    empty_feats = compute_lag_features([], ref, capacity=4)
    assert 0.0 <= empty_feats["current_occupancy_ratio"] <= 1.0
    assert empty_feats["trend_slope"] == 0.0


def test_build_feature_vector_shape() -> None:
    """Feature vector matches FEATURE_NAMES length and contains finite values."""
    ref = datetime(2026, 3, 18, 12, 0, tzinfo=timezone.utc)
    vec = build_feature_vector([], ref, horizon_hours=1, capacity=4)
    assert vec.shape == (len(FEATURE_NAMES),)
    assert np.all(np.isfinite(vec))


def test_cold_start_prediction_bounds_and_schema() -> None:
    """Empty database cold-start returns valid +1h/+2h predictions within [0..4]."""
    db = _create_memory_session()
    try:
        predictor = OccupancyPredictor(capacity=4)
        result = predictor.predict(db=db)

        validated = PredictionResponse.model_validate(result.model_dump())
        assert validated.model_mode == "cold_start"
        assert validated.cached is False
        assert len(validated.predictions) == 2
        assert [p.horizon_hours for p in validated.predictions] == [1, 2]

        for item in validated.predictions:
            assert 0 <= item.predicted_occupied_count <= 4
            assert 0.0 <= item.predicted_occupied_float <= 4.0
            assert 0.0 <= item.occupancy_percent <= 100.0
            assert item.confidence_interval.low_count <= item.confidence_interval.high_count
            assert item.confidence_interval.low_percent <= item.confidence_interval.high_percent
            assert item.density_level in ("DÜŞÜK", "ORTA", "YÜKSEK")
    finally:
        db.close()


def test_prediction_latency_under_15ms() -> None:
    """Inference and feature extraction complete well below 15ms."""
    predictor = OccupancyPredictor(capacity=4, cache_ttl_seconds=0.0)
    ref = datetime(2026, 3, 18, 10, 0, tzinfo=timezone.utc)
    samples = [
        OccupancySample(timestamp=ref - timedelta(minutes=m), occupied_count=m % 5)
        for m in range(5, 65, 10)
    ]

    # Warm call
    _ = predictor.predict(reference_dt=ref, samples=samples, use_cache=False)

    t0 = time.perf_counter()
    result = predictor.predict(reference_dt=ref, samples=samples, use_cache=False)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert result.inference_ms < 15.0
    assert elapsed_ms < 15.0


def test_ttl_cache_and_retrain_invalidation() -> None:
    """Repeated predictions hit TTL cache; retrain invalidates cached output."""
    db = _create_memory_session()
    try:
        predictor = OccupancyPredictor(capacity=4, cache_ttl_seconds=60.0)
        first = predictor.predict(db=db, use_cache=True)
        second = predictor.predict(db=db, use_cache=True)

        assert first.cached is False
        assert second.cached is True

        retrain_res = predictor.retrain(db=db)
        assert retrain_res.status == "ok"

        after_retrain = predictor.predict(db=db, use_cache=True)
        assert after_retrain.cached is False
    finally:
        db.close()


def test_retrain_with_real_telemetry_snapshots() -> None:
    """Predictor switches to 'trained' mode when >=24 chronological pairs exist."""
    db = _create_memory_session()
    try:
        base_time = datetime(2026, 3, 17, 0, 0, tzinfo=timezone.utc)
        for i in range(60):
            ts = base_time + timedelta(minutes=15 * i)
            occupied = (i % 4) + 1 if 8 <= ts.hour <= 20 else (i % 2)
            db.add(
                TelemetrySnapshot(
                    occupied_count=occupied,
                    free_count=4 - occupied,
                    barrier_state="CLOSED",
                    ultrasonic_cm=120.0,
                    fps=15.0,
                    created_at=ts,
                )
            )
        db.commit()

        predictor = OccupancyPredictor(capacity=4)
        retrain_res = predictor.retrain(db=db)
        assert retrain_res.model_mode == "trained"
        assert retrain_res.sample_count == 60
        assert retrain_res.train_mae >= 0.0

        pred = predictor.predict(db=db)
        assert pred.model_mode == "trained"
    finally:
        db.close()


def test_classify_density_thresholds() -> None:
    """Density thresholds map cleanly to DÜŞÜK, ORTA, YÜKSEK."""
    assert classify_density(0.0) == "DÜŞÜK"
    assert classify_density(35.0) == "DÜŞÜK"
    assert classify_density(50.0) == "ORTA"
    assert classify_density(70.0) == "ORTA"
    assert classify_density(75.0) == "YÜKSEK"
    assert classify_density(100.0) == "YÜKSEK"


def test_analytics_predict_and_retrain_endpoints() -> None:
    """GET /api/analytics/predict and POST /api/analytics/predict/retrain work end-to-end."""
    from app.core.config import get_settings

    headers = {"Authorization": f"Bearer {get_settings().api_token}"}
    with TestClient(app) as client:
        predict_resp = client.get("/api/analytics/predict")
        assert predict_resp.status_code == 200
        pred_model = PredictionResponse.model_validate(predict_resp.json())
        assert len(pred_model.predictions) == 2

        retrain_resp = client.post("/api/analytics/predict/retrain", headers=headers)
        assert retrain_resp.status_code == 200
        retrain_model = RetrainResponse.model_validate(retrain_resp.json())
        assert retrain_model.status == "ok"
