"""Notification center API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import require_api_token
from app.schemas.api import MarkAllReadResponse, NotificationListOut
from app.schemas.system import NotificationLevel, NotificationOut, NotificationUpdate
from app.services import repository

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListOut)
@limiter.limit("120/minute")
async def list_notifications(
    request: Request,
    unread_only: bool = False,
    level: NotificationLevel | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> NotificationListOut:
    """List recent notifications and unread count."""
    _ = request
    items = repository.list_notifications(
        db,
        unread_only=unread_only,
        level=level,
        limit=limit,
    )
    unread_count = repository.count_unread_notifications(db)
    return NotificationListOut(
        items=[NotificationOut.model_validate(item) for item in items],
        unread_count=unread_count,
        total=len(items),
    )


@router.patch("/{notification_id}/read", response_model=NotificationOut)
@limiter.limit("60/minute")
async def update_notification_read_state(
    request: Request,
    notification_id: int,
    payload: NotificationUpdate | None = Body(default=None),
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> NotificationOut:
    """Mark a single notification as read (or unread)."""
    _ = request
    is_read = payload.is_read if payload is not None else True
    updated = repository.mark_notification_read(db, notification_id, is_read=is_read)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    return NotificationOut.model_validate(updated)


@router.post("/read-all", response_model=MarkAllReadResponse)
@limiter.limit("30/minute")
async def mark_all_notifications_read(
    request: Request,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> MarkAllReadResponse:
    """Mark all unread notifications as read."""
    _ = request
    updated = repository.mark_all_notifications_read(db)
    return MarkAllReadResponse(updated=updated)
