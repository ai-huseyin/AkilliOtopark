"""Lightweight scikit-learn parking occupancy predictor with cold-start & TTL cache."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Sequence

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from app.ml.features import (
    OccupancySample,
    build_feature_vector,
    ensure_utc,
    generate_synthetic_history,
)
from app.schemas.ml import (
    ConfidenceIntervalOut,
    DensityLevel,
    HorizonPredictionOut,
    ModelMode,
    PredictionResponse,
    RetrainResponse,
)
from app.services.repository import list_occupancy_logs, list_telemetry_snapshots

MIN_REAL_TRAINING_PAIRS = 24
DEFAULT_CACHE_TTL_SECONDS = 60.0
DEFAULT_COLD_START_STD = 0.18
Z_SCORE_90 = 1.645


def classify_density(occupancy_percent: float) -> DensityLevel:
    """Classify occupancy percentage into Turkish density levels."""
    if occupancy_percent <= 35.0:
        return "DÜŞÜK"
    if occupancy_percent <= 70.0:
        return "ORTA"
    return "YÜKSEK"


def _build_supervised_dataset(
    samples: Sequence[OccupancySample],
    capacity: int,
    horizons: tuple[int, ...] = (1, 2),
) -> tuple[np.ndarray, np.ndarray]:
    """Build supervised (X, y) pairs from chronological occupancy samples."""
    ordered = sorted(samples, key=lambda s: ensure_utc(s.timestamp))
    if len(ordered) < 2:
        return np.empty((0, 11), dtype=np.float64), np.empty((0,), dtype=np.float64)

    timestamps = [ensure_utc(s.timestamp).timestamp() for s in ordered]
    features_list: list[np.ndarray] = []
    targets: list[float] = []

    # Sliding history window for fast lag lookup
    history_window: deque[OccupancySample] = deque(maxlen=64)
    target_idx = 0
    n = len(ordered)

    for idx, sample in enumerate(ordered):
        ref_dt = ensure_utc(sample.timestamp)
        history_window.append(sample)
        ref_epoch = ref_dt.timestamp()

        for horizon in horizons:
            target_epoch = ref_epoch + horizon * 3600.0
            while target_idx < n and timestamps[target_idx] < target_epoch - 900.0:
                target_idx += 1

            # Find closest sample within +-15 minutes of target_epoch
            best_idx: int | None = None
            best_diff = 901.0
            scan = max(0, target_idx - 2)
            while scan < n and timestamps[scan] <= target_epoch + 900.0:
                diff = abs(timestamps[scan] - target_epoch)
                if diff < best_diff:
                    best_diff = diff
                    best_idx = scan
                scan += 1

            if best_idx is not None:
                vec = build_feature_vector(
                    list(history_window),
                    ref_dt,
                    horizon_hours=horizon,
                    capacity=capacity,
                )
                target_ratio = max(0, min(capacity, ordered[best_idx].occupied_count)) / max(
                    1, capacity
                )
                features_list.append(vec)
                targets.append(target_ratio)

    if not features_list:
        return np.empty((0, 11), dtype=np.float64), np.empty((0,), dtype=np.float64)

    return np.vstack(features_list), np.array(targets, dtype=np.float64)


class OccupancyPredictor:
    """Predicts +1h and +2h parking occupancy with Ridge regression & cold-start."""

    def __init__(
        self,
        *,
        capacity: int = 4,
        cache_ttl_seconds: float = DEFAULT_CACHE_TTL_SECONDS,
    ) -> None:
        self.capacity = max(1, capacity)
        self.cache_ttl_seconds = max(0.0, cache_ttl_seconds)
        self._lock = threading.RLock()

        self._pipeline = self._create_pipeline()
        self._model_mode: ModelMode = "cold_start"
        self._sample_count = 0
        self._residual_std = DEFAULT_COLD_START_STD
        self._train_mae = 0.0

        self._cached_response: PredictionResponse | None = None
        self._cache_expires_at: float = 0.0

        self._fit_cold_start()

    @staticmethod
    def _create_pipeline() -> Pipeline:
        return Pipeline(
            steps=[
                ("scaler", StandardScaler()),
                ("regressor", Ridge(alpha=2.0)),
            ]
        )

    def _fit_cold_start(self) -> None:
        """Train initial model on deterministic synthetic parking profile."""
        synthetic = generate_synthetic_history(days=14, step_minutes=15, capacity=self.capacity)
        x_train, y_train = _build_supervised_dataset(synthetic, capacity=self.capacity)
        self._pipeline = self._create_pipeline()
        self._pipeline.fit(x_train, y_train)
        preds = np.clip(self._pipeline.predict(x_train), 0.0, 1.0)
        residuals = y_train - preds
        self._residual_std = max(0.08, float(np.std(residuals)))
        self._train_mae = float(mean_absolute_error(y_train, preds))
        self._model_mode = "cold_start"
        self._sample_count = 0

    def load_samples_from_db(self, db: Session, limit: int = 1000) -> list[OccupancySample]:
        """Load recent occupancy history from TelemetrySnapshot and OccupancyLog."""
        snapshots = list_telemetry_snapshots(db, limit=limit)
        samples: list[OccupancySample] = [
            OccupancySample(
                timestamp=ensure_utc(snap.created_at),
                occupied_count=snap.occupied_count,
            )
            for snap in snapshots
        ]

        if len(samples) < MIN_REAL_TRAINING_PAIRS:
            logs = list_occupancy_logs(db, limit=limit)
            samples.extend(
                OccupancySample(
                    timestamp=ensure_utc(log.created_at),
                    occupied_count=log.occupied_count,
                )
                for log in logs
            )

        samples.sort(key=lambda item: item.timestamp)
        return samples

    def train_from_samples(self, samples: Sequence[OccupancySample]) -> RetrainResponse:
        """Fit model on provided samples or fall back to cold-start if insufficient."""
        with self._lock:
            self._invalidate_cache()
            x_real, y_real = _build_supervised_dataset(samples, capacity=self.capacity)

            if len(y_real) >= MIN_REAL_TRAINING_PAIRS:
                self._pipeline = self._create_pipeline()
                self._pipeline.fit(x_real, y_real)
                preds = np.clip(self._pipeline.predict(x_real), 0.0, 1.0)
                residuals = y_real - preds
                self._residual_std = max(0.06, float(np.std(residuals)))
                self._train_mae = float(mean_absolute_error(y_real, preds))
                self._model_mode = "trained"
                self._sample_count = len(samples)
            else:
                self._fit_cold_start()
                self._sample_count = len(samples)

            return RetrainResponse(
                status="ok",
                model_mode=self._model_mode,
                sample_count=self._sample_count,
                retrained_at=datetime.now(timezone.utc),
                train_mae=round(self._train_mae, 4),
            )

    def retrain(self, db: Session) -> RetrainResponse:
        """Load database history and retrain the occupancy model."""
        samples = self.load_samples_from_db(db, limit=2000)
        return self.train_from_samples(samples)

    def _invalidate_cache(self) -> None:
        self._cached_response = None
        self._cache_expires_at = 0.0

    def predict(
        self,
        db: Session | None = None,
        *,
        reference_dt: datetime | None = None,
        samples: Sequence[OccupancySample] | None = None,
        use_cache: bool = True,
    ) -> PredictionResponse:
        """Predict +1h and +2h parking occupancy with optional 60s TTL caching."""
        with self._lock:
            now_mono = time.monotonic()
            if (
                use_cache
                and reference_dt is None
                and samples is None
                and self._cached_response is not None
                and now_mono < self._cache_expires_at
            ):
                return self._cached_response.model_copy(update={"cached": True})

            t0 = time.perf_counter()
            ref_utc = ensure_utc(reference_dt or datetime.now(timezone.utc))

            if samples is not None:
                recent_samples = list(samples)
            elif db is not None:
                recent_samples = self.load_samples_from_db(db, limit=120)
            else:
                recent_samples = []

            sample_count = len(recent_samples) if self._model_mode == "cold_start" else max(
                self._sample_count, len(recent_samples)
            )

            horizon_vectors = np.vstack(
                [
                    build_feature_vector(
                        recent_samples,
                        ref_utc,
                        horizon_hours=horizon,
                        capacity=self.capacity,
                    )
                    for horizon in (1, 2)
                ]
            )
            raw_ratios = np.clip(self._pipeline.predict(horizon_vectors), 0.0, 1.0)

            margin = Z_SCORE_90 * self._residual_std
            predictions: list[HorizonPredictionOut] = []
            for idx, horizon in enumerate((1, 2)):
                ratio = float(raw_ratios[idx])
                low_ratio = max(0.0, ratio - margin)
                high_ratio = min(1.0, ratio + margin)

                pred_float = round(ratio * self.capacity, 2)
                pred_count = int(max(0, min(self.capacity, round(pred_float))))
                occupancy_pct = round(ratio * 100.0, 1)

                predictions.append(
                    HorizonPredictionOut(
                        horizon_hours=horizon,
                        target_timestamp=ref_utc + timedelta(hours=horizon),
                        predicted_occupied_count=pred_count,
                        predicted_occupied_float=pred_float,
                        occupancy_percent=occupancy_pct,
                        confidence_interval=ConfidenceIntervalOut(
                            low_count=round(low_ratio * self.capacity, 2),
                            high_count=round(high_ratio * self.capacity, 2),
                            low_percent=round(low_ratio * 100.0, 1),
                            high_percent=round(high_ratio * 100.0, 1),
                        ),
                        density_level=classify_density(occupancy_pct),
                    )
                )

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            response = PredictionResponse(
                generated_at=ref_utc,
                model_mode=self._model_mode,
                sample_count=sample_count,
                cached=False,
                inference_ms=elapsed_ms,
                predictions=predictions,
            )

            if use_cache and reference_dt is None and samples is None and self.cache_ttl_seconds > 0:
                self._cached_response = response
                self._cache_expires_at = time.monotonic() + self.cache_ttl_seconds

            return response
