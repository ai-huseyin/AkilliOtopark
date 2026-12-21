"""System settings API endpoints with validation and live reconfiguration."""

from __future__ import annotations

from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import require_api_token
from app.schemas.api import SettingsBulkUpdateRequest, SettingsListOut
from app.schemas.system import SystemSettingCreate, SystemSettingOut
from app.services import repository

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _validate_float_range(key: str, raw: str, low: float, high: float) -> str:
    try:
        val = float(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"'{key}' geçerli bir sayı olmalıdır.",
        ) from exc
    if not (low <= val <= high):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"'{key}' {low} ile {high} arasında olmalıdır (girilen: {val}).",
        )
    return str(val)


def _validate_int_range(key: str, raw: str, low: int, high: int) -> str:
    try:
        val = int(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"'{key}' tam sayı olmalıdır.",
        ) from exc
    if not (low <= val <= high):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"'{key}' {low} ile {high} arasında olmalıdır (girilen: {val}).",
        )
    return str(val)


def _validate_bool(key: str, raw: str) -> str:
    cleaned = raw.strip().lower()
    if cleaned not in {"true", "false"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"'{key}' yalnızca 'true' veya 'false' olabilir.",
        )
    return cleaned


def _validate_enum(key: str, raw: str, allowed: frozenset[str]) -> str:
    cleaned = raw.strip().lower()
    if cleaned not in allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"'{key}' için geçersiz değer: '{raw}'. İzin verilenler: {sorted(allowed)}",
        )
    return cleaned


_SETTING_VALIDATORS: dict[str, Callable[[str], str]] = {
    "occupancy_threshold": lambda v: _validate_float_range("occupancy_threshold", v, 0.05, 0.95),
    "confidence_threshold": lambda v: _validate_float_range("confidence_threshold", v, 0.1, 0.99),
    "debounce_frames": lambda v: _validate_int_range("debounce_frames", v, 1, 30),
    "camera_analysis_fps": lambda v: _validate_int_range("camera_analysis_fps", v, 1, 30),
    "camera_stream_fps": lambda v: _validate_int_range("camera_stream_fps", v, 1, 30),
    "arduino_baudrate": lambda v: _validate_int_range("arduino_baudrate", v, 1200, 115200),
    "ultrasonic_threshold_cm": lambda v: _validate_float_range("ultrasonic_threshold_cm", v, 2.0, 400.0),
    "buzzer_enabled": lambda v: _validate_bool("buzzer_enabled", v),
    "demo_mode": lambda v: _validate_bool("demo_mode", v),
    "barrier_auto_close_seconds": lambda v: _validate_int_range("barrier_auto_close_seconds", v, 1, 120),
    "total_capacity": lambda v: _validate_int_range("total_capacity", v, 1, 4),
    "theme": lambda v: _validate_enum("theme", v, frozenset({"dark", "light"})),
    "ui_density": lambda v: _validate_enum("ui_density", v, frozenset({"comfortable", "compact"})),
    "hardware_mode": lambda v: _validate_enum("hardware_mode", v, frozenset({"simulated", "serial"})),
}


def validate_setting_item(item: SystemSettingCreate) -> SystemSettingCreate:
    """Validate known system setting keys and normalize their values."""
    validator = _SETTING_VALIDATORS.get(item.key)
    if validator is None:
        return item
    normalized_value = validator(item.value)
    return SystemSettingCreate(
        key=item.key,
        value=normalized_value,
        value_type=item.value_type,
    )


@router.get("", response_model=SettingsListOut)
@limiter.limit("120/minute")
async def get_settings_list(
    request: Request,
    db: Session = Depends(get_db),
) -> SettingsListOut:
    """Return all persisted system settings."""
    _ = request
    rows = repository.list_settings(db)
    return SettingsListOut(
        items=[SystemSettingOut.model_validate(row) for row in rows]
    )


@router.put("", response_model=SettingsListOut)
@limiter.limit("30/minute")
async def update_settings_bulk(
    request: Request,
    payload: SettingsBulkUpdateRequest,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> SettingsListOut:
    """Validate, persist, and dynamically apply system settings in bulk."""
    validated_items = [validate_setting_item(item) for item in payload.settings]
    updated_rows = [
        repository.upsert_setting(db, item) for item in validated_items
    ]

    orchestrator = getattr(request.app.state, "orchestrator", None)
    if orchestrator is not None:
        orchestrator.apply_runtime_settings(
            {row.key: row.value for row in updated_rows},
            broadcast=True,
        )

    return SettingsListOut(
        items=[SystemSettingOut.model_validate(row) for row in updated_rows]
    )
