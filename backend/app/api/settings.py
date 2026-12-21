"""System settings API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import require_api_token
from app.schemas.api import SettingsBulkUpdateRequest, SettingsListOut
from app.schemas.system import SystemSettingOut
from app.services import repository

router = APIRouter(prefix="/api/settings", tags=["settings"])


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
    """Create or update system settings in bulk."""
    _ = request
    updated_rows = [
        repository.upsert_setting(db, item) for item in payload.settings
    ]
    return SettingsListOut(
        items=[SystemSettingOut.model_validate(row) for row in updated_rows]
    )
