"""ORM-based repository functions for safe, parameterized database access."""

from datetime import datetime, timezone

from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session

from app.models.parking import OccupancyLog, ParkingSpot
from app.models.system import Notification, SystemSetting, TelemetrySnapshot
from app.schemas.parking import OccupancyLogCreate, ParkingSpotUpdate
from app.schemas.system import (
    NotificationCreate,
    SystemSettingCreate,
    TelemetrySnapshotCreate,
)


def list_parking_spots(db: Session) -> list[ParkingSpot]:
    """Return all parking spots ordered by code (P1..P4)."""
    stmt = select(ParkingSpot).order_by(ParkingSpot.code.asc())
    return list(db.scalars(stmt).all())


def get_parking_spot_by_code(db: Session, code: str) -> ParkingSpot | None:
    """Return a single parking spot by its code (e.g., 'P1')."""
    stmt = select(ParkingSpot).where(ParkingSpot.code == code)
    return db.scalar(stmt)


def update_parking_spot(
    db: Session,
    code: str,
    payload: ParkingSpotUpdate,
) -> ParkingSpot | None:
    """Update fields on an existing parking spot and track occupancy change time."""
    spot = get_parking_spot_by_code(db, code)
    if spot is None:
        return None

    updates = payload.model_dump(exclude_unset=True)
    if "is_occupied" in updates and updates["is_occupied"] != spot.is_occupied:
        spot.last_changed_at = datetime.now(timezone.utc)

    for field_name, value in updates.items():
        setattr(spot, field_name, value)

    db.commit()
    db.refresh(spot)
    return spot


def create_occupancy_log(db: Session, payload: OccupancyLogCreate) -> OccupancyLog:
    """Persist a new occupancy transition event."""
    log = OccupancyLog(**payload.model_dump())
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def list_occupancy_logs(
    db: Session,
    *,
    spot_code: str | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    limit: int = 100,
) -> list[OccupancyLog]:
    """List recent occupancy logs, optionally filtered by spot code and date range."""
    stmt = select(OccupancyLog).order_by(desc(OccupancyLog.created_at), desc(OccupancyLog.id))
    if spot_code is not None:
        stmt = stmt.where(OccupancyLog.spot_code == spot_code)
    if start_at is not None:
        stmt = stmt.where(OccupancyLog.created_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(OccupancyLog.created_at <= end_at)
    stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())


def get_setting(db: Session, key: str) -> SystemSetting | None:
    """Fetch a system setting by key."""
    return db.get(SystemSetting, key)


def list_settings(db: Session) -> list[SystemSetting]:
    """List all system settings ordered by key."""
    stmt = select(SystemSetting).order_by(SystemSetting.key.asc())
    return list(db.scalars(stmt).all())


def upsert_setting(db: Session, payload: SystemSettingCreate) -> SystemSetting:
    """Create or update a system setting using ORM."""
    existing = db.get(SystemSetting, payload.key)
    if existing is None:
        setting = SystemSetting(**payload.model_dump())
        db.add(setting)
    else:
        existing.value = payload.value
        existing.value_type = payload.value_type
        setting = existing

    db.commit()
    db.refresh(setting)
    return setting


def create_notification(db: Session, payload: NotificationCreate) -> Notification:
    """Create a new operator/system notification."""
    notification = Notification(**payload.model_dump())
    db.add(notification)
    db.commit()
    db.refresh(notification)
    return notification


def list_notifications(
    db: Session,
    *,
    unread_only: bool = False,
    level: str | None = None,
    limit: int = 50,
) -> list[Notification]:
    """List notifications ordered newest first."""
    stmt = select(Notification).order_by(desc(Notification.created_at), desc(Notification.id))
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    if level:
        stmt = stmt.where(Notification.level == level)
    stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())


def mark_notification_read(db: Session, notification_id: int, is_read: bool = True) -> Notification | None:
    """Update read state of a notification."""
    notification = db.get(Notification, notification_id)
    if notification is None:
        return None
    notification.is_read = is_read
    db.commit()
    db.refresh(notification)
    return notification


def mark_all_notifications_read(db: Session) -> int:
    """Mark all unread notifications as read and return updated row count."""
    stmt = (
        update(Notification)
        .where(Notification.is_read.is_(False))
        .values(is_read=True)
    )
    result = db.execute(stmt)
    db.commit()
    return int(result.rowcount or 0)


def count_unread_notifications(db: Session) -> int:
    """Return total number of unread notifications."""
    stmt = select(func.count(Notification.id)).where(Notification.is_read.is_(False))
    return int(db.scalar(stmt) or 0)


def create_telemetry_snapshot(
    db: Session,
    payload: TelemetrySnapshotCreate,
) -> TelemetrySnapshot:
    """Store a periodic telemetry snapshot."""
    snapshot = TelemetrySnapshot(**payload.model_dump())
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot


def list_telemetry_snapshots(
    db: Session,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    limit: int = 120,
) -> list[TelemetrySnapshot]:
    """List recent telemetry snapshots ordered newest first, with optional date filter."""
    stmt = select(TelemetrySnapshot).order_by(
        desc(TelemetrySnapshot.created_at), desc(TelemetrySnapshot.id)
    )
    if start_at is not None:
        stmt = stmt.where(TelemetrySnapshot.created_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(TelemetrySnapshot.created_at <= end_at)
    stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())
