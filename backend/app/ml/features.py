"""Feature engineering utilities for 1-2 hour parking occupancy forecasting."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from typing import Sequence

import numpy as np

FEATURE_NAMES: tuple[str, ...] = (
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "is_weekend",
    "current_occupancy_ratio",
    "avg_15m",
    "avg_30m",
    "avg_60m",
    "trend_slope",
    "horizon_hours",
)


@dataclass(frozen=True, slots=True)
class OccupancySample:
    """Normalized occupancy observation used for feature extraction."""

    timestamp: datetime
    occupied_count: int


def ensure_utc(dt: datetime) -> datetime:
    """Return a timezone-aware UTC datetime."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_time_features(target_dt: datetime) -> dict[str, float]:
    """Compute cyclic hour/day-of-week encodings and weekend indicator."""
    utc_dt = ensure_utc(target_dt)
    fractional_hour = utc_dt.hour + (utc_dt.minute / 60.0) + (utc_dt.second / 3600.0)
    hour_angle = (2.0 * math.pi * fractional_hour) / 24.0
    dow_angle = (2.0 * math.pi * utc_dt.weekday()) / 7.0

    return {
        "hour_sin": math.sin(hour_angle),
        "hour_cos": math.cos(hour_angle),
        "dow_sin": math.sin(dow_angle),
        "dow_cos": math.cos(dow_angle),
        "is_weekend": 1.0 if utc_dt.weekday() >= 5 else 0.0,
    }


def _window_mean(
    ratios: list[tuple[float, float]],
    window_minutes: float,
    fallback: float,
) -> float:
    """Compute average occupancy ratio over samples within `window_minutes` ago."""
    values = [ratio for age_min, ratio in ratios if 0.0 <= age_min <= window_minutes]
    if not values:
        return fallback
    return sum(values) / len(values)


def compute_lag_features(
    samples: Sequence[OccupancySample],
    reference_dt: datetime,
    capacity: int = 4,
) -> dict[str, float]:
    """Compute current occupancy ratio, rolling averages (15/30/60m), and trend slope."""
    safe_capacity = max(1, capacity)
    ref_utc = ensure_utc(reference_dt)

    if not samples:
        default_ratio = _synthetic_baseline_ratio(ref_utc)
        return {
            "current_occupancy_ratio": default_ratio,
            "avg_15m": default_ratio,
            "avg_30m": default_ratio,
            "avg_60m": default_ratio,
            "trend_slope": 0.0,
        }

    recent: list[tuple[float, float]] = []
    for sample in samples:
        ts = ensure_utc(sample.timestamp)
        age_min = (ref_utc - ts).total_seconds() / 60.0
        if age_min >= 0.0:
            clamped = max(0, min(safe_capacity, sample.occupied_count))
            recent.append((age_min, clamped / safe_capacity))

    if not recent:
        default_ratio = _synthetic_baseline_ratio(ref_utc)
        return {
            "current_occupancy_ratio": default_ratio,
            "avg_15m": default_ratio,
            "avg_30m": default_ratio,
            "avg_60m": default_ratio,
            "trend_slope": 0.0,
        }

    # Sort newest first (smallest age_min)
    recent.sort(key=lambda item: item[0])
    current_ratio = recent[0][1]
    avg_15m = _window_mean(recent, 15.0, current_ratio)
    avg_30m = _window_mean(recent, 30.0, avg_15m)
    avg_60m = _window_mean(recent, 60.0, avg_30m)

    # Linear slope of occupancy ratio per hour over the last 60 minutes
    window_60 = [( -age_min / 60.0, ratio) for age_min, ratio in recent if age_min <= 60.0]
    if len(window_60) >= 2:
        xs = np.array([item[0] for item in window_60], dtype=np.float64)
        ys = np.array([item[1] for item in window_60], dtype=np.float64)
        x_mean = float(xs.mean())
        denom = float(np.sum((xs - x_mean) ** 2))
        if denom > 1e-9:
            trend_slope = float(np.sum((xs - x_mean) * (ys - float(ys.mean()))) / denom)
            trend_slope = max(-2.0, min(2.0, trend_slope))
        else:
            trend_slope = 0.0
    else:
        trend_slope = 0.0

    return {
        "current_occupancy_ratio": current_ratio,
        "avg_15m": avg_15m,
        "avg_30m": avg_30m,
        "avg_60m": avg_60m,
        "trend_slope": trend_slope,
    }


def build_feature_vector(
    samples: Sequence[OccupancySample],
    reference_dt: datetime,
    horizon_hours: int,
    capacity: int = 4,
) -> np.ndarray:
    """Build a 1D float64 feature vector matching `FEATURE_NAMES`."""
    ref_utc = ensure_utc(reference_dt)
    target_utc = ref_utc + timedelta(hours=horizon_hours)
    time_feats = compute_time_features(target_utc)
    lag_feats = compute_lag_features(samples, ref_utc, capacity=capacity)

    combined = {
        **time_feats,
        **lag_feats,
        "horizon_hours": float(horizon_hours),
    }
    return np.array([combined[name] for name in FEATURE_NAMES], dtype=np.float64)


def _synthetic_baseline_ratio(dt: datetime) -> float:
    """Return realistic occupancy ratio [0..1] for morning/noon/evening peak hours."""
    utc_dt = ensure_utc(dt)
    hour = utc_dt.hour + (utc_dt.minute / 60.0)
    is_weekend = utc_dt.weekday() >= 5

    # Gaussian peaks for morning (09:30), lunch (13:00), and evening (18:30)
    morning_peak = 0.65 * math.exp(-((hour - 9.5) ** 2) / (2.0 * 1.8**2))
    lunch_peak = 0.55 * math.exp(-((hour - 13.0) ** 2) / (2.0 * 1.6**2))
    evening_peak = 0.72 * math.exp(-((hour - 18.5) ** 2) / (2.0 * 2.0**2))

    base = 0.12
    if is_weekend:
        # Weekends have softer morning commute and higher afternoon shopping activity
        morning_peak *= 0.45
        lunch_peak *= 1.15
        evening_peak *= 0.9

    ratio = base + max(morning_peak, lunch_peak, evening_peak)
    return max(0.0, min(1.0, ratio))


def generate_synthetic_history(
    days: int = 14,
    step_minutes: int = 15,
    capacity: int = 4,
    seed: int = 42,
) -> list[OccupancySample]:
    """Generate deterministic synthetic parking history for cold-start training."""
    rng = np.random.default_rng(seed)
    end_dt = datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc)
    total_steps = int((days * 24 * 60) / step_minutes)
    start_dt = end_dt - timedelta(minutes=total_steps * step_minutes)

    samples: list[OccupancySample] = []
    for step in range(total_steps):
        ts = start_dt + timedelta(minutes=step * step_minutes)
        baseline = _synthetic_baseline_ratio(ts)
        noisy_ratio = float(np.clip(baseline + rng.normal(0.0, 0.08), 0.0, 1.0))
        occupied = int(round(noisy_ratio * capacity))
        samples.append(OccupancySample(timestamp=ts, occupied_count=occupied))

    return samples
